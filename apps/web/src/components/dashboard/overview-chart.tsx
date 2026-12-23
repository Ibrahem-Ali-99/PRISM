"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, XAxis, YAxis } from "recharts";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import type { DocumentRow, ReconException } from "@/lib/api";
import { humanize, reviewState, Tone } from "@/lib/present";

const TONE_COLOR: Record<Tone, string> = {
  success: "var(--chart-2)",
  warning: "var(--chart-3)",
  danger: "var(--chart-4)",
  info: "var(--chart-1)",
  neutral: "var(--chart-5)",
};

const VIEWS = {
  state: { label: "Review state", description: "Every document, by what it needs next" },
  reasons: { label: "Exception reasons", description: "Open exceptions by reason, counting every reconciliation run" },
  received: { label: "Received", description: "Documents by the day they were received" },
} as const;
type View = keyof typeof VIEWS;

const RECEIVED = {
  clear: { label: "No issues flagged", color: "var(--chart-2)" },
  attention: { label: "Needs a person", color: "var(--chart-3)" },
  other: { label: "Not reviewed yet", color: "var(--chart-5)" },
};

function tally<T>(items: T[], key: (item: T) => string) {
  const totals = new Map<string, number>();
  items.forEach((item) => totals.set(key(item), (totals.get(key(item)) ?? 0) + 1));
  return totals;
}

/** dashboard-01 interactive chart card. The sample time range becomes a choice between three real breakdowns. */
export function OverviewChart({ documents, exceptions }: { documents: DocumentRow[]; exceptions: ReconException[] }) {
  const [view, setView] = useState<View>("state");

  const tones = new Map(documents.map((doc) => [reviewState(doc).label, reviewState(doc).tone]));
  const state = [...tally(documents, (doc) => reviewState(doc).label)]
    .map(([name, total]) => ({ name, total, fill: name === "Processing failed" ? "#6f1d18" : TONE_COLOR[tones.get(name) ?? "neutral"] }))
    .sort((a, b) => b.total - a.total);
  const reasons = [...tally(exceptions, (item) => humanize(item.reason_code))]
    .map(([name, total]) => ({ name, total, fill: "var(--chart-1)" }))
    .sort((a, b) => b.total - a.total);

  const days = new Map<string, { day: string; clear: number; attention: number; other: number }>();
  [...documents].sort((a, b) => a.created_at.localeCompare(b.created_at)).forEach((doc) => {
    const day = new Date(doc.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    const row = days.get(day) ?? { day, clear: 0, attention: 0, other: 0 };
    const tone = reviewState(doc).tone;
    row[tone === "success" ? "clear" : tone === "warning" || tone === "danger" ? "attention" : "other"] += 1;
    days.set(day, row);
  });

  const rows = view === "reasons" ? reasons : state;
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
      <CardContent className="px-3 @[620px]/card:px-5">
        {view === "received" ? (
          <ChartContainer config={RECEIVED} className="aspect-auto h-[300px] w-full">
            <BarChart data={[...days.values()]} accessibilityLayer>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="day" tickLine={false} axisLine={false} tickMargin={8} />
              <YAxis allowDecimals={false} width={28} tickLine={false} axisLine={false} />
              <ChartTooltip content={<ChartTooltipContent />} />
              <ChartLegend content={<ChartLegendContent />} />
              {(Object.keys(RECEIVED) as (keyof typeof RECEIVED)[]).map((key) => (
                <Bar key={key} dataKey={key} stackId="day" fill={`var(--color-${key})`} maxBarSize={72} isAnimationActive={false} />
              ))}
            </BarChart>
          </ChartContainer>
        ) : rows.length ? (
          <ChartContainer config={{ total: { label: view === "reasons" ? "Exceptions" : "Documents" } }} className="aspect-auto h-[300px] w-full">
            <BarChart data={rows} layout="vertical" margin={{ right: 32 }} accessibilityLayer>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="name" width={160} tickLine={false} axisLine={false} interval={0} tick={{ fontSize: 13 }} />
              <ChartTooltip content={<ChartTooltipContent />} />
              <Bar dataKey="total" radius={5} maxBarSize={24} isAnimationActive={false}>
                {rows.map((row) => <Cell key={row.name} fill={row.fill} />)}
                <LabelList dataKey="total" position="right" fontSize={13} />
              </Bar>
            </BarChart>
          </ChartContainer>
        ) : (
          <p className="grid h-[300px] place-items-center text-sm text-muted-foreground">No open exceptions.</p>
        )}
      </CardContent>
    </Card>
  );
}
