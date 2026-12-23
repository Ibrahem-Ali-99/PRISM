"""In-memory Odoo for ERP sync tests: purchase order lines, taxes and vendor bills."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class FakeOdoo:
    """Records vendor bills; a named call can fail or be interrupted once."""

    def __init__(self) -> None:
        self.bills: dict[int, dict] = {}
        self.po_lines: dict[int, dict] = {}  # by Odoo id; unknown ids are a received, untaxed line
        self.taxes = {1: 15.0}  # percent, price excluded
        self.currencies = {"USD": 1, "EUR": 2}
        self.rounding = "round_per_line"
        self.ignore_tax_totals = False
        self.total_drift = 0.0  # added to the total Odoo reports, to force a mismatch
        self.failures: dict[str, BaseException] = {}  # raised before the call takes effect
        self.lost_replies: dict[str, BaseException] = {}  # raised after it took effect
        self.hooks: dict = {}
        self.writes: list[str] = []  # calls made with allow_write
        self.logins: set[str] = set()
        self.user_email: str | bool = "integration@example.com"
        self.uid = 7
        self.username = "prism_integration"

    def from_settings(self, *, integration: bool = False) -> FakeOdoo:
        self.logins.add("integration" if integration else "admin")
        return self

    def connect(self) -> None:
        pass

    def external_id(self, model: str, record_id: int) -> str:
        return f"odoo:{model}:{record_id}"

    def po_line(self, line_id: int) -> dict:
        return self.po_lines.get(line_id, {"received": 1, "price": 1, "taxes": []})

    def _bill_view(self, bill_id: int) -> dict:
        bill = self.bills[bill_id]
        untaxed, by_tax, per_line_tax = Decimal(0), {}, Decimal(0)
        for line in bill["lines"]:
            base = _money(Decimal(str(line["quantity"])) * Decimal(str(line["price_unit"])))
            untaxed += base
            for tax_id in line["tax_ids"]:
                raw = base * Decimal(str(self.taxes[tax_id])) / 100
                by_tax[tax_id] = by_tax.get(tax_id, Decimal(0)) + raw
                per_line_tax += _money(raw)
        tax = per_line_tax if self.rounding == "round_per_line" else sum(map(_money, by_tax.values()), Decimal(0))
        if "tax_totals" in bill and not self.ignore_tax_totals:  # Odoo's manual tax correction
            [group] = bill["tax_totals"]["subtotals"][0]["tax_groups"]
            tax = Decimal(str(group["tax_amount_currency"]))
        code = next(name for name, i in self.currencies.items() if i == bill["currency_id"])
        return {
            "id": bill_id,
            "state": bill["state"],
            "move_type": bill["move_type"],
            "ref": bill["ref"],
            "partner_id": [bill["partner_id"], "S"],
            "currency_id": [bill["currency_id"], code],
            "amount_untaxed": float(untaxed),
            "amount_tax": float(tax),
            "amount_total": float(untaxed + tax) + self.total_drift,
            "invoice_line_ids": [bill_id * 100 + n for n in range(len(bill["lines"]))],
        }

    def search_read(self, model, domain, fields, **_kwargs):
        wanted = domain[0][2]
        if model == "res.currency":
            return [{"id": self.currencies[wanted], "decimal_places": 2}] if wanted in self.currencies else []
        return [self._bill_view(wanted)] if wanted in self.bills else []

    def execute_kw(self, model, method, args=None, kwargs=None, *, allow_write=False):
        call = f"{model}.{method}"
        if allow_write:
            self.writes.append(call)
        if call in self.hooks:
            self.hooks.pop(call)()
        if call in self.failures:
            raise self.failures.pop(call)
        result = self._apply(call, args)
        if call in self.lost_replies:
            raise self.lost_replies.pop(call)
        return result

    def _new_bill(self, **values) -> int:
        bill_id = len(self.bills) + 1
        self.bills[bill_id] = {"move_type": "in_invoice", "state": "draft", "partner_id": 1, "ref": False,
                               "currency_id": 1, "lines": [], **values}
        return bill_id

    def _apply(self, call, args):
        if call == "res.users.read":
            return [{"email": self.user_email}]
        if call == "res.company.search_read":
            return [{"tax_calculation_rounding_method": self.rounding}]
        if call == "account.tax.read":
            return [{"id": i, "amount": self.taxes[i], "amount_type": "percent", "price_include": False,
                     "include_base_amount": False,
                     "tax_group_id": [1, "Taxes"]} for i in args[0]]
        if call == "purchase.order.line.read":
            return [{"id": i, "product_id": [1, "P"], "product_uom": [1, "Units"],
                     "taxes_id": self.po_line(i)["taxes"]} for i in args[0]]
        if call == "purchase.order.read":
            return [{"name": "PO1", "partner_id": [1, "S"], "invoice_ids": list(self.bills)}]
        if call == "account.move.search":
            wanted = {field: value for field, _, value in args[0]}
            return [i for i, bill in self.bills.items() if all(bill.get(k) == v for k, v in wanted.items())]
        if call == "account.move.create":
            values = dict(args[0])
            lines = [{**line, "tax_ids": line["tax_ids"][0][2]} for _, _, line in values.pop("invoice_line_ids")]
            return self._new_bill(**values, lines=lines)
        if call == "purchase.order.action_create_invoice":
            # Odoo's own button: everything received, with the default purchase tax.
            self._new_bill(lines=[
                {"purchase_line_id": i, "quantity": pol["received"], "price_unit": pol["price"], "tax_ids": [1]}
                for i, pol in self.po_lines.items()
            ])
        if call == "account.move.write":
            self.bills[args[0][0]].update(args[1])
        if call == "account.move.line.read":
            out = []
            for line_id in args[0]:
                line = self.bills[line_id // 100]["lines"][line_id % 100]
                base = _money(Decimal(str(line["quantity"])) * Decimal(str(line["price_unit"])))
                out.append({**line, "name": line.get("name", ""), "price_subtotal": float(base),
                            "purchase_line_id": [line["purchase_line_id"], "POL"]})
            return out
        return []
