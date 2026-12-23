import { EmptyNote } from "@/components/prism/Panel";
import { Status } from "@/components/prism/Status";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { money } from "@/lib/present";
import type { ReviewLineItem } from "./types";

const quantityKey = (row: ReviewLineItem) => (row.qty === undefined && row.quantity !== undefined ? "quantity" : "qty");

export function LinesPanel({
  lines,
  subtotal,
  readOnly,
  onChange,
}: {
  lines: ReviewLineItem[];
  subtotal: string | undefined;
  readOnly: boolean;
  onChange: (index: number, patch: Partial<ReviewLineItem>) => void;
}) {
  if (!lines.length) {
    return <EmptyNote>No line items were extracted. An invoice without lines cannot pass reconciliation.</EmptyNote>;
  }
  const totals = lines.map((row) => {
    if (row.line_total != null) return Number(row.line_total);
    const quantity = Number(row[quantityKey(row)]);
    const price = Number(row.unit_price);
    return Number.isFinite(quantity) && Number.isFinite(price) ? quantity * price : NaN;
  });
  const sum = totals.reduce((a, b) => a + b, 0);
  const agrees = subtotal ? Math.abs(sum - Number(subtotal)) < 0.01 : null;
  const input = "h-8 rounded-md border border-input bg-card px-2 text-right font-mono text-[13px]";

  return (
    <>
      <Table className="text-[13.5px]">
        <TableHeader className="bg-(--surface-muted)">
          <TableRow>
            <TableHead className="px-4">Item</TableHead>
            <TableHead className="text-right">Qty</TableHead>
            <TableHead className="text-right">Unit price</TableHead>
            <TableHead className="px-4 text-right">Line total</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {lines.map((row, index) => {
            const key = quantityKey(row);
            const name = row.description ?? row.sku ?? "";
            return (
              <TableRow key={index}>
                <TableCell className="whitespace-normal px-4 py-2.5">
                  {readOnly ? (
                    <span className="font-medium">{name || "Unnamed item"}</span>
                  ) : (
                    <input aria-label={`Line ${index + 1} description`} value={name} onChange={(e) => onChange(index, { description: e.target.value })} className={`${input} w-full min-w-32 text-left font-sans`} />
                  )}
                  {row.sku && row.description ? <span className="block font-mono text-[12px] text-muted-foreground">{row.sku}</span> : null}
                </TableCell>
                <TableCell className="text-right font-mono">
                  {readOnly ? (
                    row[key] ?? "—"
                  ) : (
                    <input type="number" aria-label={`Line ${index + 1} quantity`} value={row[key] ?? ""} onChange={(e) => onChange(index, { [key]: Number(e.target.value) })} className={`${input} w-20`} />
                  )}
                </TableCell>
                <TableCell className="text-right font-mono">
                  {readOnly ? (
                    money(row.unit_price)
                  ) : (
                    <input type="number" aria-label={`Line ${index + 1} unit price`} value={row.unit_price ?? ""} onChange={(e) => onChange(index, { unit_price: Number(e.target.value) })} className={`${input} w-24`} />
                  )}
                </TableCell>
                <TableCell className="px-4 text-right font-mono">{money(totals[index])}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-3 text-[13.5px]">
        <span>
          Lines add to <strong className="font-mono">{money(sum)}</strong>
          {subtotal ? <>, recorded subtotal <strong className="font-mono">{money(subtotal)}</strong></> : null}
        </span>
        {agrees === null ? (
          <Status tone="neutral">No subtotal to compare</Status>
        ) : (
          <Status tone={agrees ? "success" : "danger"}>{agrees ? "Amounts agree" : "Amounts differ"}</Status>
        )}
      </div>
    </>
  );
}
