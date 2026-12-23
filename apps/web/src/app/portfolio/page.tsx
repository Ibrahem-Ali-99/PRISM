import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, FileCheck2, GitCompareArrows, ShieldCheck, Signature } from "lucide-react";
import { Logo } from "@/components/brand/Logo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = {
  title: "PRISM: supplier invoices checked against orders and receipts",
  description: "Document intelligence with governed ERP automation. A synthetic, read-only demonstration.",
};

const REPOSITORY = "https://github.com/Ibrahem-Ali-99/PRISM";
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const SAMPLE_REVIEW = "/extraction-review/029cbe32-a36d-46f7-a27d-e60a19d7dedc";
const HERO = { width: 2096, height: 1366 };
const HERO_MOBILE = { width: 712, height: 1086 };

const STAGES = [
  { name: "Ingestion", does: "Invoices and supporting documents are uploaded and fingerprinted.", stops: "A file seen before is flagged as a duplicate." },
  { name: "Extraction", does: "Header fields and line items are read from digital PDFs, with OCR for scans.", stops: "Scans go to a person." },
  { name: "Matching", does: "Suppliers and products are matched to the catalogue synced from Odoo.", stops: "An ambiguous match is not guessed." },
  { name: "Reconciliation", does: "Invoice, purchase order and goods receipt are compared line by line.", stops: "Missing lines, over-billing and price differences are held." },
  { name: "Approval", does: "A reviewer submits the matched invoice and a different person approves it.", stops: "Nothing is approved automatically." },
  { name: "ERP", does: "After explicit authorization, a draft vendor bill is created in Odoo.", stops: "A replay does not create a second bill." },
];

const CAPABILITIES = [
  { icon: FileCheck2, title: "Evidence beside every value", text: "Each field keeps its confidence and how it was read. Where the source position was recorded, it is highlighted on the page." },
  { icon: GitCompareArrows, title: "Three-way reconciliation", text: "Quantities and prices are checked against what was ordered and what arrived, under a tolerance policy." },
  { icon: ShieldCheck, title: "Fails closed", text: "Incomplete or inconsistent data blocks the next step, and ERP sync checks the stored invoice again." },
  { icon: Signature, title: "Controlled ERP writes", text: "Review, approval and authorization are separate steps. A send creates a draft vendor bill and also updates email fields on the Odoo company, partner and users." },
];

const EVIDENCE = [
  { figure: "195 of 297", tag: "Regression figure", claim: "documents needed no correction on the templates PRISM was built for.", limit: "Synthetic documents used during development, so a regression figure." },
  { figure: "0 of 195", tag: "Not independent", claim: "of those were automated with a wrong value, line items included.", limit: "Re-measured after the fixes, so not independent evidence." },
  { figure: "26 of 26", tag: "Structured inputs", claim: "held-out reconciliation cases were decided correctly.", limit: "Structured inputs, not extracted documents." },
  { figure: "35 of 70", tag: "Previous code", claim: "ready invoices from new suppliers were wrong in an independent test of the previous code.", limit: "Fixed in this release, and confirmed only on data already seen." },
  { figure: "0 of 216", tag: "Unseen layouts", claim: "documents on unseen layouts were automated. All went to manual review.", limit: "Extraction does not generalize to new layouts." },
];

function Workspace({ children = "Open the recorded workspace" }: { children?: React.ReactNode }) {
  return (
    <Button asChild size="lg" className="h-11 px-5 text-[15px]">
      <Link href="/overview">
        {children} <ArrowRight />
      </Link>
    </Button>
  );
}

export default function PortfolioPage() {
  return (
    <div className="min-h-screen bg-card">
      <header className="border-b">
        <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between gap-4 px-5">
          <Logo />
          <nav className="flex items-center gap-6 text-[14px] text-muted-foreground" aria-label="Page">
            <a href="#workflow" className="hidden hover:text-foreground md:inline">Workflow</a>
            <a href="#evidence" className="hidden hover:text-foreground md:inline">Evidence</a>
            <Link href="/evaluation-lab" className="hover:text-foreground">Evaluation Lab</Link>
            <a href={REPOSITORY} className="inline-flex items-center gap-1.5 hover:text-foreground">
              GitHub
            </a>
          </nav>
        </div>
      </header>

      <main>
        <section className="bg-background">
          <div className="mx-auto max-w-[1360px] px-5 pt-12 lg:pt-16">
            <div className="grid gap-8 lg:grid-cols-[1.25fr_1fr] lg:items-end">
              <h1 className="text-balance text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] sm:text-[48px] 2xl:text-[60px]">
                Check every supplier invoice against what you ordered and received
              </h1>
              <div>
                <p className="max-w-[52ch] text-[17px] leading-relaxed text-muted-foreground">
                  PRISM reads procurement documents, reconciles them with purchase orders and goods receipts, and
                  creates a draft bill in Odoo only after a person approves and authorizes it.
                </p>
                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <Workspace />
                  <Button asChild size="lg" variant="outline" className="h-11 text-[15px]">
                    <Link href={SAMPLE_REVIEW}>See a document review</Link>
                  </Button>
                </div>
                <p className="mt-3 text-sm text-muted-foreground">
                  A synthetic, read-only demonstration. No sign-up, no customer data.
                </p>
              </div>
            </div>
            <figure className="mt-10 pb-12">
              <div className="rounded-xl border bg-card p-2 shadow-[0_24px_60px_-28px_rgba(18,26,43,0.35)] sm:p-3">
                {/* A phone gets its own crop: the two-pane image is unreadable at that width. */}
                <picture>
                  <source media="(min-width: 640px)" srcSet={`${BASE}/portfolio/review.png`} width={HERO.width} height={HERO.height} />
                  <img
                    src={`${BASE}/portfolio/review-mobile.png`}
                    width={HERO_MOBILE.width}
                    height={HERO_MOBILE.height}
                    alt="PRISM document review of a synthetic invoice: extracted fields with their confidence"
                    className="block h-auto w-full"
                  />
                </picture>
              </div>
              <figcaption className="mt-3 text-center text-sm text-muted-foreground">
                The document review screen, on a hand-written synthetic record.
              </figcaption>
            </figure>
          </div>
        </section>

        <section id="workflow" className="border-y">
          <div className="mx-auto max-w-[1360px] px-5 py-16">
            <h2 className="text-[26px] font-semibold tracking-[-0.015em]">From PDF to draft bill, with a stop at each step</h2>
            <p className="mt-2 max-w-[62ch] text-muted-foreground">
              Automation that moves money needs to know when not to continue. Each stage states what holds a document.
            </p>
            <ol className="mt-10 grid gap-x-5 gap-y-8 sm:grid-cols-2 lg:grid-cols-6">
              {STAGES.map((stage, index) => (
                <li key={stage.name} className="flex flex-col border-t-2 border-brand pt-3">
                  <h3 className="text-[15px] font-semibold">
                    <span className="mr-2 font-mono text-[13px] text-brand">{index + 1}</span>
                    {stage.name}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{stage.does}</p>
                  <p className="mt-3 border-l-2 border-warning pl-2.5 text-sm leading-snug">{stage.stops}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="bg-background">
          <div className="mx-auto max-w-[1360px] px-5 py-16">
            <h2 className="text-[26px] font-semibold tracking-[-0.015em]">Built for the person who signs off</h2>
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {CAPABILITIES.map((item) => (
                <Card key={item.title} className="gap-3 shadow-xs">
                  <CardHeader className="gap-3">
                    <item.icon className="size-6 text-brand" aria-hidden="true" />
                    <CardTitle className="leading-snug">{item.title}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <CardDescription className="leading-relaxed">{item.text}</CardDescription>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        <section id="evidence" className="border-t">
          <div className="mx-auto max-w-[1360px] px-5 py-16">
            <h2 className="text-[26px] font-semibold tracking-[-0.015em]">What has been measured, and where it stops</h2>
            <p className="mt-2 max-w-[68ch] text-muted-foreground">
              PRISM is a template-specific demonstration with human review. It is not general invoice automation.
              Scanned documents require review, and invoices whose lines are not extracted are held.
            </p>
            <Card className="mt-8 gap-0 py-0 shadow-xs">
              <ul className="divide-y">
                {EVIDENCE.map((row) => (
                  <li key={row.figure + row.claim} className="grid gap-3 px-5 py-5 md:grid-cols-[170px_1.3fr_1fr] md:items-center md:gap-8 lg:px-7">
                    <span className="text-[28px] font-semibold tabular-nums tracking-tight">{row.figure}</span>
                    <span className="text-[16px]">{row.claim}</span>
                    <span className="flex flex-col items-start gap-1.5 text-sm text-muted-foreground">
                      <Badge variant="outline">{row.tag}</Badge>
                      {row.limit}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
            <p className="mt-5 text-[14px]">
              <Link href="/evaluation-lab" className="font-medium text-brand underline underline-offset-4">
                Read every cohort in the Evaluation Lab
              </Link>
            </p>
          </div>
        </section>

        <section className="bg-sidebar text-white">
          <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-6 px-5 py-12">
            <div>
              <h2 className="text-[22px] font-semibold tracking-[-0.01em]">Look through the recorded workspace</h2>
              <p className="mt-1 text-[14px] text-sidebar-foreground">
                Synthetic records, captured before the reconciliation fixes. Uploads and ERP writes are disabled.
              </p>
            </div>
            <Workspace />
          </div>
        </section>
      </main>
    </div>
  );
}
