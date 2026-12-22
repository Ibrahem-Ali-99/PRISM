"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, CatalogProduct, CatalogSupplier, CatalogSyncRun } from "@/lib/api";
import { writeControlProps } from "@/showcase/config";
export default function SuppliersProductsPage() {
  const [tab, setTab] = useState<"suppliers" | "products">("suppliers");
  const [q, setQ] = useState("");
  const [suppliers, setSuppliers] = useState<CatalogSupplier[]>([]);
  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [syncRuns, setSyncRuns] = useState<CatalogSyncRun[]>([]);
  const [message, setMessage] = useState("");
  const [selected, setSelected] = useState<CatalogSupplier | CatalogProduct | null>(null);

  const load = useCallback(async () => {
    const params = { q: q || undefined, page };
    if (tab === "suppliers") {
      const res = await api.catalogSuppliers(params);
      setSuppliers(res.items);
      setTotal(res.total);
    } else {
      const res = await api.catalogProducts(params);
      setProducts(res.items);
      setTotal(res.total);
    }
    const runs = await api.catalogSyncRuns();
    setSyncRuns(runs);
  }, [tab, q, page]);

  useEffect(() => {
    load().catch(() => setMessage("Failed to load catalog."));
  }, [load]);

  async function syncOdoo() {
    setMessage("Starting Odoo catalog sync…");
    try {
      const run = await api.syncOdooCatalog();
      setMessage(`Sync ${run.status}: ${run.records_upserted} upserted / ${run.records_seen} seen`);
      await load();
    } catch {
      setMessage("Sync failed — is local Odoo running?");
    }
  }

  const pageSize = 20;
  const pages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Suppliers & Products"
        subtitle="Tenant catalog from read-only Odoo synchronization."
      />
      <div className="prism-card flex flex-wrap items-center gap-3 p-4">
        <button type="button" className="rounded-md bg-[var(--accent)] px-3 py-2 text-sm text-white" {...writeControlProps} onClick={syncOdoo}>
          Sync from Odoo (read-only)
        </button>
        <span className="text-sm text-[var(--muted)]">{message}</span>
        {syncRuns[0] && (
          <span className="text-xs text-[var(--muted)]">
            Last sync: {syncRuns[0].status} · {syncRuns[0].records_seen} records
          </span>
        )}
      </div>
      <div className="flex gap-2">
        {(["suppliers", "products"] as const).map((t) => (
          <button
            key={t}
            type="button"
            className={`rounded-md px-3 py-1 text-sm ${tab === t ? "bg-[var(--accent)] text-white" : "bg-[var(--surface)]"}`}
            onClick={() => {
              setTab(t);
              setPage(1);
              setSelected(null);
            }}
          >
            {t === "suppliers" ? "Suppliers" : "Products"}
          </button>
        ))}
        <input
          className="ml-auto rounded border border-[var(--border)] bg-transparent px-3 py-1 text-sm"
          placeholder="Search catalog…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2 overflow-x-auto prism-card">
          <table className="prism-table w-full text-sm">
            <thead>
              <tr>
                <th>Name</th>
                <th>Identifier</th>
                <th>ERP</th>
              </tr>
            </thead>
            <tbody>
              {tab === "suppliers"
                ? suppliers.map((s) => (
                    <tr
                      key={s.id}
                      className="cursor-pointer hover:bg-[var(--surface)]"
                      onClick={() => setSelected(s)}
                    >
                      <td>{s.name}</td>
                      <td className="font-mono text-xs">{s.normalized_name}</td>
                      <td className="text-xs">{s.erp_external_id ?? "—"}</td>
                    </tr>
                  ))
                : products.map((p) => (
                    <tr
                      key={p.id}
                      className="cursor-pointer hover:bg-[var(--surface)]"
                      onClick={() => setSelected(p)}
                    >
                      <td>{p.name}</td>
                      <td className="font-mono text-xs">{p.sku ?? p.mpn ?? "—"}</td>
                      <td className="text-xs">{p.erp_external_id ?? "—"}</td>
                    </tr>
                  ))}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-[var(--border)] p-3 text-xs">
            <span>
              Page {page} / {pages} ({total} total)
            </span>
            <div className="flex gap-2">
              <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </button>
              <button type="button" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
                Next
              </button>
            </div>
          </div>
        </div>
        <div className="prism-card p-4 text-sm">
          <h3 className="mb-2 font-medium">Record details</h3>
          {!selected && <p className="text-[var(--muted)]">Select a row to view details.</p>}
          {selected && "normalized_name" in selected && (
            <dl className="space-y-2">
              <div>
                <dt className="text-[var(--muted)]">Supplier</dt>
                <dd>{selected.name}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">ERP ID</dt>
                <dd className="font-mono text-xs">{selected.erp_external_id}</dd>
              </div>
            </dl>
          )}
          {selected && !("normalized_name" in selected) && (
            <dl className="space-y-2">
              <div>
                <dt className="text-[var(--muted)]">Product</dt>
                <dd>{selected.name}</dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">SKU / MPN</dt>
                <dd className="font-mono text-xs">
                  {selected.sku ?? "—"} / {selected.mpn ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">UOM</dt>
                <dd>{selected.uom_code ?? "—"}</dd>
              </div>
            </dl>
          )}
        </div>
      </div>
    </div>
  );
}