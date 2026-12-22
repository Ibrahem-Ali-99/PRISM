import Link from "next/link";

const CAPABILITIES = [
  "Hybrid PDF + OCR extraction with confidence attribution",
  "Supplier & SKU entity matching without benchmark oracles",
  "Three-way PO / receipt / invoice reconciliation",
  "Human-in-the-loop review before ERP authorization",
  "Odoo draft vendor bill integration with idempotent sync",
];

export default function PortfolioPage() {
  return (
    <div className="min-h-screen" style={{ background: "linear-gradient(165deg, #0c1218 0%, #152433 45%, #1f4d73 100%)" }}>
      <header className="max-w-6xl mx-auto px-6 py-8 flex items-center justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-[0.2em] text-white/50">Portfolio</p>
          <h1 className="text-3xl font-semibold text-white tracking-tight">PRISM</h1>
          <p className="text-white/70 mt-1 text-[15px]">Document intelligence for industrial procurement</p>
        </div>
        <Link
          href="/overview"
          className="px-4 py-2 rounded-[6px] text-[13px] bg-white text-[#152433] font-medium"
        >
          Open interactive workspace
        </Link>
      </header>

      <main className="max-w-6xl mx-auto px-6 pb-16 grid lg:grid-cols-2 gap-12 items-start">
        <section>
          <h2 className="text-2xl font-semibold text-white leading-snug">
            From supplier PDF to authorized ERP bill — with evidence at every step
          </h2>
          <p className="mt-4 text-[15px] text-white/75 leading-relaxed">
            PRISM ingests invoices and supporting documents, extracts structured fields and line items, matches
            suppliers and products to your catalog, reconciles against purchase orders and receipts, and only then
            allows an explicit sync to Odoo.
          </p>
          <ul className="mt-8 space-y-3">
            {CAPABILITIES.map((c) => (
              <li key={c} className="flex gap-3 text-[14px] text-white/85">
                <span className="text-emerald-400 shrink-0">✓</span>
                {c}
              </li>
            ))}
          </ul>
          <p className="mt-8 text-[12px] text-white/45">
            Public metrics and screenshots use recorded synthetic evaluation cohorts — not customer production data.
            Extraction works on the document templates it was built for and does not generalize to unseen layouts.
            Scanned documents require human review. Invoices whose line items are not extracted are held for review.
            On familiar templates 195 of 297 synthetic documents need no correction; on unseen layouts, 0 of 216 do.
          </p>
        </section>

        <section className="prism-card p-6 bg-white/95">
          <h3 className="text-[13px] uppercase tracking-[0.08em] text-[color:var(--text-muted)]">
            Recorded demonstration
          </h3>
          <p className="mt-3 text-[14px] text-[color:var(--text)] leading-relaxed">
            Explore a fully interactive workspace backed by frozen fixtures: document review, reconciliation,
            integrations, and Evaluation Lab metrics. Uploads and ERP financial writes are disabled; all data is
            synthetic.
          </p>
          <Link
            href="/overview"
            className="inline-flex mt-6 px-4 py-2.5 rounded-[6px] text-[14px] text-white font-medium"
            style={{ background: "var(--accent)" }}
          >
            Launch recorded workspace →
          </Link>
          <div className="mt-6 pt-6 border-t space-y-2" style={{ borderColor: "var(--border)" }}>
            <Link href="/evaluation-lab" className="block text-[13px] text-[color:var(--accent)] font-medium">
              Evaluation Lab →
            </Link>
            <Link href="/extraction-review/029cbe32-a36d-46f7-a27d-e60a19d7dedc" className="block text-[13px] text-[color:var(--accent)] font-medium">
              Sample extraction review →
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}