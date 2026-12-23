import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, FileCheck2, GitCompareArrows, ShieldCheck, Signature } from "lucide-react";
import { Logo } from "@/components/brand/Logo";
import { BENCHMARK_HEADLINES } from "@/components/evaluation/benchmark";
import { PreviewFooter } from "@/components/preview/PreviewFooter";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export const metadata: Metadata = {
  title: "PRISM: supplier invoices checked against orders and receipts",
  description: "Document intelligence with governed ERP automation.",
};

const REPOSITORY = "https://github.com/Ibrahem-Ali-99/PRISM";
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const SAMPLE_REVIEW = "/extraction-review/2d593df7-7950-493b-81c7-15c6b8f2ea50";
const HERO = { width: 2296, height: 1268 };
const HERO_MOBILE = { width: 724, height: 1100 };

const STAGES = [
  { name: "Ingestion", does: "Invoices and supporting documents are uploaded and fingerprinted.", stops: "A file seen before is flagged as a duplicate." },
  { name: "Extraction", does: "Header fields and line items are read from digital PDFs, with OCR for scans.", stops: "Scans go to a person." },
  { name: "Matching", does: "Suppliers and products are matched to the catalogue synced from Odoo.", stops: "An ambiguous match is not guessed." },
  { name: "Reconciliation", does: "Invoice, purchase order and goods receipt are compared line by line.", stops: "Missing lines, over-billing and price differences are held." },
  { name: "Approval", does: "A reviewer submits the matched invoice and a different person approves it.", stops: "Nothing is approved automatically." },
  { name: "ERP", does: "After explicit authorization, a draft vendor bill is created in Odoo.", stops: "A replay does not create a second bill." },
];

const CAPABILITIES = [
  { icon: FileCheck2, title: "Evidence beside every value", text: "Each field keeps its confidence and how it was read. Where the source position is known, it is highlighted on the page." },
  { icon: GitCompareArrows, title: "Three-way reconciliation", text: "Quantities and prices are checked against what was ordered and what arrived, under a tolerance policy." },
  { icon: ShieldCheck, title: "Fails closed", text: "Incomplete or inconsistent data blocks the next step, and ERP sync checks the stored invoice again." },
  { icon: Signature, title: "Controlled ERP writes", text: "Review, approval and authorization are separate steps. A send creates a draft vendor bill; nothing is posted or paid." },
];

function Workspace({ children = "Open the workspace" }: { children?: React.ReactNode }) {
  return (
    <Button asChild size="lg" className="h-11 px-5 text-[15px]">
      <Link href="/overview">
        {children} <ArrowRight />
      </Link>
    </Button>
  );
}

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-card">
      <header className="border-b">
        <div className="mx-auto flex h-16 max-w-[1360px] items-center justify-between gap-4 px-5">
          <Logo />
          <nav className="flex items-center gap-6 text-[14px] text-muted-foreground" aria-label="Page">
            <a href="#workflow" className="hidden hover:text-foreground md:inline">Workflow</a>
            <a href="#benchmark" className="hidden hover:text-foreground md:inline">Benchmark</a>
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
              </div>
            </div>
            <section id="benchmark" aria-labelledby="benchmark-title" className="mt-10">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <h2 id="benchmark-title" className="text-[18px] font-semibold tracking-[-0.01em]">500-invoice benchmark</h2>
                <Link href="/evaluation-lab" className="text-[14px] font-medium text-brand underline underline-offset-4">
                  How it was measured
                </Link>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border lg:grid-cols-6">
                {BENCHMARK_HEADLINES.map((item) => (
                  <div key={item.label} className="flex flex-col-reverse justify-end gap-1 bg-card px-4 py-4">
                    <dt className="text-[13px] leading-snug text-muted-foreground">{item.label}</dt>
                    <dd className="text-[22px] font-semibold tabular-nums tracking-tight sm:text-[24px]">{item.figure}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-2 text-[13px] text-muted-foreground">
                400 valid test invoices and 100 with planted errors, on two supplier layouts. Scans go to a person.
              </p>
            </section>
            <figure className="mt-10 pb-12">
              <div className="rounded-xl border bg-card p-2 shadow-[0_24px_60px_-28px_rgba(18,26,43,0.35)] sm:p-3">
                {/* A phone gets its own crop: the two-pane image is unreadable at that width. */}
                <picture>
                  <source media="(min-width: 640px)" srcSet={`${BASE}/landing/review.png`} width={HERO.width} height={HERO.height} />
                  <img
                    src={`${BASE}/landing/review-mobile.png`}
                    width={HERO_MOBILE.width}
                    height={HERO_MOBILE.height}
                    alt="PRISM document review of an invoice: extracted fields beside the page they came from"
                    className="block h-auto w-full"
                  />
                </picture>
              </div>
              <figcaption className="mt-3 text-center text-sm text-muted-foreground">
                Document review: each extracted value beside the page it came from.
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

        <section className="bg-sidebar text-white">
          <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-6 px-5 py-12">
            <div>
              <h2 className="text-[22px] font-semibold tracking-[-0.01em]">Look through the workspace</h2>
              <p className="mt-1 text-[14px] text-sidebar-foreground">
                Invoices, reconciliation, approvals and the draft bills sent to Odoo.
              </p>
            </div>
            <Workspace />
          </div>
        </section>
      </main>
      <PreviewFooter />
    </div>
  );
}
