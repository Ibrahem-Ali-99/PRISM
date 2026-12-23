import { BENCHMARK_RUNS } from "@/components/evaluation/benchmark";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Block } from "@/components/workspace/parts";

const EVIDENCE = "https://github.com/Ibrahem-Ali-99/PRISM/tree/main/docs/evidence/validation";

export function BenchmarkRuns() {
  return (
    <div className="space-y-3">
      <Block title="500-invoice benchmark: both runs" note="Scored once each, on new suppliers and a new seed for the second run.">
        <Table className="@max-[640px]/main:text-[12px] [&_td]:@max-[640px]/main:px-2 [&_th]:whitespace-normal [&_th]:@max-[640px]/main:px-2 @max-[640px]/main:[&_td]:whitespace-normal">
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Measure</TableHead>
              <TableHead>First run, before two fixes</TableHead>
              <TableHead className="pr-4">Second run, after them</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {BENCHMARK_RUNS.map(([measure, first, second]) => (
              <TableRow key={measure}>
                <TableCell className="pl-4 font-medium whitespace-normal">{measure}</TableCell>
                <TableCell className="whitespace-normal tabular-nums text-muted-foreground">{first}</TableCell>
                <TableCell className="pr-4 whitespace-normal tabular-nums">{second}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Block>
      <div className="grid items-start gap-3 text-[13.5px] leading-relaxed @[900px]/main:grid-cols-3">
        <Block title="Method">
          <div className="space-y-2 px-4 py-3">
            <p>Each run has 400 valid invoices and 100 with a planted error, 20 each of wrong price, wrong quantity, wrong total, duplicate and billed over received.</p>
            <p>Every invoice went through the API and worker, was matched against purchase orders and receipts in Odoo 18, and if cleared was approved and written as a draft bill. The plan and answers were committed before processing.</p>
          </div>
        </Block>
        <Block title="Limits">
          <div className="space-y-2 px-4 py-3">
            <p>Synthetic one-page digital invoices on two layouts the extractors were developed against, with exact supplier and SKU matches in Odoo, one worker, one machine (Ryzen 7 9800X3D).</p>
            <p>The second run shows the fixes hold on new data. It is not a blind test of unknown defects, and it does not show general invoice automation.</p>
          </div>
        </Block>
        <Block title="The invoice that was not processed">
          <div className="space-y-2 px-4 py-3">
            <p>In the second run, W-0258 stayed queued: upload queued the task before saving its database rows. It counts as a miss and was not retried.</p>
            <p>Fixed since: rows are saved first, and a lost job is queued again or shown as failed. Checked with 200 concurrent uploads and a deleted queue. The benchmark was not rerun.</p>
          </div>
        </Block>
      </div>
      <p className="text-[12.5px] text-muted-foreground">
        Raw results and frozen inputs:{" "}
        <a className="underline underline-offset-2" href={`${EVIDENCE}/e2e_500`}>first run</a>,{" "}
        <a className="underline underline-offset-2" href={`${EVIDENCE}/e2e_500_after_fix`}>second run</a>,{" "}
        <a className="underline underline-offset-2" href={`${EVIDENCE}/upload_reliability.md`}>upload fix</a>.
      </p>
    </div>
  );
}
