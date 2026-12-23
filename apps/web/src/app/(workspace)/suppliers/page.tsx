"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, ChevronLeft, ChevronRight, Package, RefreshCw } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Chips, Heading, SearchField, SplitView } from "@/components/workspace/layout";
import { Facts, ListRow, Notice } from "@/components/workspace/parts";
import { api, CatalogProduct, CatalogSupplier, CatalogSyncRun } from "@/lib/api";
import { humanize, when } from "@/lib/present";
import { writeControlProps } from "@/showcase/config";

type Tab = "suppliers" | "products";
type Item = CatalogSupplier | CatalogProduct;

const PAGE_SIZE = 20;
const isSupplier = (item: Item): item is CatalogSupplier => "normalized_name" in item;
const code = (item: Item) => (isSupplier(item) ? item.normalized_name : (item.sku ?? item.mpn ?? "No SKU"));

function Detail({ item }: { item: Item }) {
  const rows: [string, React.ReactNode][] = isSupplier(item)
    ? [["Matching name", item.normalized_name], ["Active", item.is_active ? "Yes" : "No"]]
    : [["SKU", item.sku ?? "—"], ["Manufacturer part", item.mpn ?? "—"], ["Unit", item.uom_code ?? "—"],
        ...Object.entries(item.specs ?? {}).map(([key, value]): [string, React.ReactNode] => [humanize(key), String(value)])];
  return (
    <div className="space-y-3 p-4">
      <div>
        <p className="text-[12.5px] text-muted-foreground">{isSupplier(item) ? "Supplier" : "Product"}</p>
        <h2 className="text-[17px] font-semibold break-words">{item.name}</h2>
      </div>
      <Facts
        rows={[
          ...rows,
          ["ERP record", <span key="erp" className="font-mono text-[12px]">{item.erp_external_id ?? "—"}</span>],
          ["Data as of", item.erp_freshness_at ? when(item.erp_freshness_at) : "—"],
        ]}
      />
      <p className="text-[12.5px] text-muted-foreground">Read from Odoo. Changes are made there and arrive with the next sync.</p>
    </div>
  );
}

export default function SuppliersProductsPage() {
  const [tab, setTab] = useState<Tab>("suppliers");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<Item[] | null>(null);
  const [total, setTotal] = useState(0);
  const [lastSync, setLastSync] = useState<CatalogSyncRun | null>(null);
  const [message, setMessage] = useState<{ text: string; tone: "info" | "danger" } | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  const load = useCallback(async () => {
    const params = { q: q || undefined, page };
    const res = tab === "suppliers" ? await api.catalogSuppliers(params) : await api.catalogProducts(params);
    setItems(res.items);
    setTotal(res.total);
    // Sync history is extra: the catalogue is still usable without it.
    api.catalogSyncRuns().then((runs) => setLastSync(runs[0] ?? null), () => setLastSync(null));
  }, [tab, q, page]);

  useEffect(() => {
    load().catch(() => setMessage({ text: "Failed to load catalog.", tone: "danger" }));
  }, [load]);

  async function syncOdoo() {
    setMessage({ text: "Starting Odoo catalog sync…", tone: "info" });
    try {
      const run = await api.syncOdooCatalog();
      await load();
      setMessage({ text: `Sync ${run.status}: ${run.records_upserted} upserted / ${run.records_seen} seen`, tone: "info" });
    } catch {
      setMessage({ text: "Sync failed. Check that Odoo is running.", tone: "danger" });
    }
  }

  // The recorded demo returns the whole catalogue whatever is typed, so the search is applied here too.
  const needle = q.toLowerCase();
  const visible = (items ?? []).filter((item) => !needle || `${item.name} ${code(item)}`.toLowerCase().includes(needle));
  const selected = visible.find((item) => item.id === selectedId) ?? visible[0];
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const Icon = tab === "suppliers" ? Building2 : Package;

  return (
    <div className="space-y-4">
      <Heading
        title="Suppliers and products"
        description="The catalogue that entity matching compares documents against, synchronized read-only from Odoo."
        actions={<Button variant="outline" {...writeControlProps} onClick={syncOdoo}><RefreshCw /> Sync from Odoo</Button>}
      />
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      {lastSync ? <p className="text-[12.5px] text-muted-foreground">Last sync {lastSync.status}, {lastSync.records_seen} records.</p> : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Chips
          label="Catalogue"
          value={tab}
          onChange={(value) => { setTab(value); setPage(1); setItems(null); setSelectedId(null); }}
          options={[{ value: "suppliers", label: "Suppliers" }, { value: "products", label: "Products" }]}
        />
        <SearchField value={q} onChange={(value) => { setQ(value); setPage(1); }} label="Search catalogue" />
      </div>
      <SplitView
        title="Catalogue record"
        open={open}
        onOpenChange={setOpen}
        list={
          <div className="overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
            {!items ? <EmptyNote>Loading catalogue…</EmptyNote> : !visible.length ? <EmptyNote>Nothing matches.</EmptyNote> : null}
            <ul className="divide-y">
              {visible.map((item) => (
                <ListRow key={item.id} selected={item.id === selected?.id} onSelect={() => { setSelectedId(item.id); setOpen(true); }}>
                  <span className="flex items-center gap-3">
                    <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted"><Icon aria-hidden="true" className="size-4 text-muted-foreground" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[13.5px] font-medium">{item.name}</span>
                      <span className="block truncate font-mono text-[12px] text-muted-foreground">{code(item)}</span>
                    </span>
                    <Status tone={item.erp_external_id ? "info" : "neutral"}>{item.erp_external_id ? "In ERP" : "Local only"}</Status>
                  </span>
                </ListRow>
              ))}
            </ul>
            <div className="flex items-center justify-between border-t px-4 py-2 text-[12.5px] text-muted-foreground">
              <span>Page {page} of {pages}, {total} total</span>
              <span className="flex gap-1">
                <Button variant="outline" size="icon" className="size-7" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft /></Button>
                <Button variant="outline" size="icon" className="size-7" aria-label="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)}><ChevronRight /></Button>
              </span>
            </div>
          </div>
        }
        detail={selected ? <Detail item={selected} /> : <EmptyNote>Select a record.</EmptyNote>}
      />
    </div>
  );
}
