import { CircleCheck, CircleDashed, CircleX } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { humanize, money } from "@/lib/present";
import type { Match, ReviewField, ReviewLineItem } from "./types";

type Check = { name: string; detail: string; passed: boolean | null };

const amount = (value: unknown) => (value === undefined || value === null || value === "" ? NaN : Number(value));
const agrees = (a: number, b: number) => Math.abs(a - b) < 0.005;

function compare(name: string, parts: number[], expected: number, missing: string): Check {
  if (!parts.length || parts.some(Number.isNaN) || Number.isNaN(expected)) return { name, detail: missing, passed: null };
  const sum = parts.reduce((total, part) => total + part, 0);
  const passed = agrees(sum, expected);
  return { name, detail: passed ? `${money(sum)} matches` : `${money(sum)} against ${money(expected)}`, passed };
}

/** Arithmetic over the values on screen. It is not a validation or reconciliation result from the server. */
export function ValueChecks({ fields, lines, supplier }: { fields: Record<string, ReviewField>; lines: ReviewLineItem[]; supplier?: Match }) {
  const subtotal = amount(fields.subtotal?.value);
  const checks: Check[] = [
    compare(
      "Line items add to the subtotal",
      lines.map((line) => amount(line.qty ?? line.quantity) * amount(line.unit_price)),
      subtotal,
      lines.length ? "A quantity, price or subtotal is missing" : "No line items extracted",
    ),
    compare(
      "Subtotal plus tax gives the total",
      [subtotal, amount(fields.tax?.value ?? fields.tax_total?.value)],
      amount(fields.total_due?.value ?? fields.total?.value),
      "Subtotal, tax or total is missing",
    ),
  ];
  return (
    <Card className="flex-1 gap-3 py-4 shadow-xs">
      <CardHeader className="px-4">
        <CardTitle>Checks on these values</CardTitle>
        <CardDescription>Arithmetic on what is shown, not a reconciliation result.</CardDescription>
      </CardHeader>
      <CardContent className="px-4">
        <ul className="divide-y text-sm">
          {checks.map((check) => {
            const Icon = check.passed === null ? CircleDashed : check.passed ? CircleCheck : CircleX;
            const color = check.passed === null ? "text-muted-foreground" : check.passed ? "text-success" : "text-danger";
            return (
              <li key={check.name} className="flex gap-3 py-2">
                <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-hidden="true" />
                <span className="flex min-w-0 flex-1 flex-wrap justify-between gap-x-3">
                  <span className="font-medium">{check.name}</span>
                  <span className={`tabular-nums ${color}`}>{check.detail}</span>
                </span>
              </li>
            );
          })}
        </ul>
        {supplier ? (
          <p className="mt-2 border-t pt-3 text-sm">
            <span className="text-muted-foreground">Supplier match: </span>
            <span className="font-medium">{supplier.selected_display ?? "No record selected"}</span>
            <span className="text-muted-foreground"> · {humanize(supplier.status ?? "unmatched")}</span>
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
