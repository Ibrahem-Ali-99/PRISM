"use client";

import { useState } from "react";
import { AlertTriangle, CalendarDays } from "lucide-react";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Breakdown, BreakdownRow, reviewStateRows, tally } from "@/components/prism/Breakdown";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { DocumentRow, ReconException } from "@/lib/api";
import { humanize, reviewState } from "@/lib/present";

const VIEWS = {
  state: { label: "Review state", description: "Every document, by what it needs next" },
  reasons: { label: "Exception reasons", description: "Open exceptions by reason, counting every reconciliation run" },
  received: { label: "Received", description: "Documents by the day they were received" },
} as const;
type View = keyof typeof VIEWS;

/** dashboard-01 interactive chart card. The sample time range becomes a choice between three real breakdowns. */
export function OverviewChart({ documents, exceptions }: { documents: DocumentRow[]; exceptions: ReconException[] }) {
  const [view, setView] = useState<View>("state");

  const reasons: BreakdownRow[] = tally(exceptions, (item) => humanize(item.reason_code))
    .map(([label, count]) => ({ label, count, tone: "neutral", Icon: AlertTriangle }));

  const days = new Map<string, { clear: number; attention: number; other: number }>();
  [...documents].sort((a, b) => a.created_at.localeCompare(b.created_at)).forEach((doc) => {
    const day = new Date(doc.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    const row = days.get(day) ?? { clear: 0, attention: 0, other: 0 };
    const tone = reviewState(doc).tone;
    row[tone === "success" ? "clear" : tone === "warning" || tone === "danger" ? "attention" : "other"] += 1;
    days.set(day, row);
  });
  const received: BreakdownRow[] = [...days].map(([label, day]) => ({
    label,
    count: day.clear + day.attention + day.other,
    tone: "neutral",
    Icon: CalendarDays,
    parts: [
      { label: "No issues flagged", count: day.clear, tone: "success" },
      { label: "Needs a person", count: day.attention, tone: "warning" },
      { label: "Not reviewed yet", count: day.other, tone: "neutral" },
    ],
  }));

  const rows = view === "reasons" ? reasons : view === "received" ? received : reviewStateRows(documents);
  const total = view === "reasons" ? exceptions.length : documents.length;
  return (
    <Card className="@container/card min-w-0 gap-4 py-5 shadow-xs">
      <CardHeader className="px-5">
        <CardTitle>{VIEWS[view].label}</CardTitle>
        <CardDescription>{VIEWS[view].description}</CardDescription>
        <CardAction>
          <ToggleGroup
            type="single"
            variant="outline"
            size="sm"
            value={view}
            onValueChange={(value) => value && setView(value as View)}
            className="hidden @[620px]/card:flex"
          >
            {Object.entries(VIEWS).map(([key, item]) => (
              <ToggleGroupItem key={key} value={key} className="px-3">{item.label}</ToggleGroupItem>
            ))}
          </ToggleGroup>
          <Select value={view} onValueChange={(value) => setView(value as View)}>
            <SelectTrigger size="sm" className="w-40 @[620px]/card:hidden" aria-label="Chart view">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(VIEWS).map(([key, item]) => (
                <SelectItem key={key} value={key}>{item.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col px-5">
        {rows.length ? (
          <>
            <Breakdown rows={rows} total={total} label={VIEWS[view].label} />
            <p className="mt-auto border-t pt-3 text-[12px] text-muted-foreground">
              Bars show the share of all {total} {view === "reasons" ? "open exceptions" : "documents"}.
            </p>
          </>
        ) : (
          <p className="grid flex-1 place-items-center py-10 text-sm text-muted-foreground">
            {view === "reasons" ? "No open exceptions." : "No documents."}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
