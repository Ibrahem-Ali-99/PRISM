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
        <div className="flex gap-3">
          <Link
            href="/login"
            className="px-4 py-2 rounded-[6px] text-[13px] border border-white/25 text-white hover:bg-white/10"
          >
            Live workspace
          </Link>
          <Link
            href="/overview"
            className="px-4 py-2 rounded-[6px] text-[13px] bg-white text-[#152433] font-medium"
          >
            Open app
          </Link>
        </div>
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
          </p>
        </section>

        <section className="prism-card p-6 bg-white/95">
          <h3 className="text-[13px] uppercase tracking-[0.08em] text-[color:var(--text-muted)]">Demonstration paths</h3>
          <div className="mt-4 space-y-4">
            <div className="rounded-lg border p-4" style={{ borderColor: "var(--border)" }}>
              <h4 className="font-semibold text-[15px]">Interactive workspace</h4>
              <p className="mt-1 text-[13px] text-[color:var(--text-muted)]">
                Full stack on localhost: PostgreSQL, Redis, Celery, FastAPI, Next.js, Odoo. Sign in with dev seed users.
              </p>
              <Link href="/login" className="inline-block mt-3 text-[13px] text-[color:var(--accent)] font-medium">
                Sign in →
              </Link>
            </div>
            <div className="rounded-lg border p-4" style={{ borderColor: "var(--border)" }}>
              <h4 className="font-semibold text-[15px]">Recorded showcase</h4>
              <p className="mt-1 text-[13px] text-[color:var(--text-muted)]">
                Run with <code className="text-[12px]">NEXT_PUBLIC_SHOWCASE_MODE=1</code> after{" "}
                <code className="text-[12px]">scripts/record_showcase_snapshot.py</code>. Mutations disabled; fixtures only.
              </p>
            </div>
            <div className="rounded-lg border p-4" style={{ borderColor: "var(--border)" }}>
              <h4 className="font-semibold text-[15px]">Evaluation & architecture</h4>
              <p className="mt-1 text-[13px] text-[color:var(--text-muted)]">
                See <code>docs/BENCHMARK_REPORT.md</code> and <code>docs/architecture.md</code> for verified engineering
                results.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}