import { Cohort, percent, Rate } from "./summary";

type Measure = { title: string; meaning: string; better: "Higher is better" | "Lower is better"; read: (cohort: Cohort) => Rate | number };

const MEASURES: Measure[] = [
  { title: "Header fields read correctly", meaning: "F1 on critical fields, digital PDFs", better: "Higher is better", read: (c) => c.digital_pdf.critical_fields.f1 },
  { title: "Line items read correctly", meaning: "F1 on line cells, digital PDFs", better: "Higher is better", read: (c) => c.digital_pdf.line_cells.f1 },
  { title: "Valid invoices automated", meaning: "Digital invoices with nothing wrong that were marked ready", better: "Higher is better", read: (c) => c.automation_valid_digital },
  { title: "Wrong invoices marked ready", meaning: "Share of ready invoices that should not have been", better: "Lower is better", read: (c) => c.incorrect_automatic_readiness },
  { title: "Reconciliation false passes", meaning: "Critical discrepancies that reconciliation let through", better: "Lower is better", read: (c) => c.reconciliation_critical_false_pass },
];

const COLORS = ["bg-(--chart-1)", "bg-(--chart-3)"];

/** Each cohort's value on a 0 to 100% scale; rates also show their count and 95% interval. */
export function CohortComparison({ cohorts }: { cohorts: Cohort[] }) {
  return (
    <div>
      <ul className="flex flex-wrap gap-x-5 gap-y-1 border-b px-4 py-2 text-[12.5px]">
        {cohorts.map((cohort, index) => (
          <li key={cohort.label} className="flex items-center gap-2">
            <span aria-hidden="true" className={`size-2.5 rounded-sm ${COLORS[index % COLORS.length]}`} />
            {cohort.label} <span className="text-muted-foreground">({cohort.documents} documents)</span>
          </li>
        ))}
      </ul>
      <dl className="divide-y">
        {MEASURES.map((measure) => (
          <div key={measure.title} className="grid gap-2 px-4 py-3 @[760px]/main:grid-cols-[260px_minmax(0,1fr)] @[760px]/main:gap-5">
            <dt>
              <span className="block text-[13.5px] font-medium">{measure.title}</span>
              <span className="block text-[12px] text-muted-foreground">{measure.meaning}. {measure.better}.</span>
            </dt>
            <dd className="min-w-0 space-y-1.5 self-center">
              {cohorts.map((cohort, index) => {
                const value = measure.read(cohort);
                const rate = typeof value === "number" ? value : value.rate;
                const interval = typeof value === "number" ? null : value.wilson_95ci;
                return (
                  <div key={cohort.label} className="grid grid-cols-[minmax(0,1fr)_108px] items-center gap-3">
                    <span aria-hidden="true">
                    <span className="relative block h-3 rounded-sm bg-muted">
                      {rate === null ? null : <span className={`absolute inset-y-0 left-0 rounded-sm ${COLORS[index % COLORS.length]}`} style={{ width: `${rate * 100}%` }} />}
                    </span>
                    {/* Error bar on its own track, so it never crosses the value bar. */}
                    {interval ? (
                      <span className="relative mt-0.5 block h-2">
                        <span className="absolute inset-y-0 border-x-2 border-foreground/70" style={{ left: percent(interval[0]), width: percent(interval[1] - interval[0]) }}>
                          <span className="absolute inset-x-0 top-[3px] h-0.5 bg-foreground/70" />
                        </span>
                      </span>
                    ) : null}
                    </span>
                    <span className="text-right text-[12.5px] leading-4 tabular-nums" title={interval ? `95% CI ${percent(interval[0])} to ${percent(interval[1])}` : undefined}>
                      <span className="sr-only">{cohort.label}: </span>
                      <span className="font-semibold">{rate === null ? "None ready" : percent(rate)}</span>
                      {typeof value === "number" ? null : <span className="block text-[11.5px] text-muted-foreground">{value.numerator} of {value.denominator}</span>}
                    </span>
                  </div>
                );
              })}
            </dd>
          </div>
        ))}
      </dl>
      <p className="border-t px-4 py-2 text-[12px] text-muted-foreground">The capped line under a bar is its 95% confidence interval.</p>
    </div>
  );
}
