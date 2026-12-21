"""Odoo XML-RPC client — read-heavy; guarded writes for draft vendor bills only."""

from __future__ import annotations

import xmlrpc.client
from dataclasses import dataclass
from typing import Any

from prism_api.config import settings

FORBIDDEN_ODOO_METHODS = frozenset(
    {
        "action_post",
        "action_payment_register",
        "button_mark_paid",
        "create_payment",
    }
)


@dataclass
class OdooClient:
    url: str
    db: str
    username: str
    password: str
    uid: int | None = None
    _models: xmlrpc.client.ServerProxy | None = None

    @classmethod
    def from_settings(cls, *, integration: bool = False) -> OdooClient:
        if integration:
            return cls(
                url=settings.odoo_url.rstrip("/"),
                db=settings.odoo_db,
                username=settings.odoo_integration_username,
                password=settings.odoo_integration_password,
            )
        return cls(
            url=settings.odoo_url.rstrip("/"),
            db=settings.odoo_db,
            username=settings.odoo_username,
            password=settings.odoo_password,
        )

    def connect(self) -> None:
        common = xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/common")
        uid = common.authenticate(self.db, self.username, self.password, {})
        if not uid:
            raise RuntimeError("odoo_authentication_failed")
        self.uid = int(uid)
        self._models = xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/object")

    @property
    def models(self) -> xmlrpc.client.ServerProxy:
        if not self._models or not self.uid:
            self.connect()
        assert self._models and self.uid
        return self._models

    def execute_kw(
        self,
        model: str,
        method: str,
        args: list | None = None,
        kwargs: dict | None = None,
        *,
        allow_write: bool = False,
    ) -> Any:
        if method in FORBIDDEN_ODOO_METHODS:
            raise PermissionError(f"odoo_method_forbidden:{method}")
        if method in {"create", "write", "unlink"} and not allow_write:
            raise PermissionError("odoo_write_requires_allow_write_flag")
        assert self.uid
        return self.models.execute_kw(
            self.db,
            self.uid,
            self.password,
            model,
            method,
            args or [],
            kwargs or {},
        )

    def search_read(
        self,
        model: str,
        domain: list,
        fields: list[str],
        *,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        assert self.uid
        return self.models.execute_kw(
            self.db,
            self.uid,
            self.password,
            model,
            "search_read",
            [domain],
            {"fields": fields, "limit": limit, "offset": offset},
        )

    def external_id(self, model: str, record_id: int) -> str:
        return f"odoo:{model}:{record_id}"