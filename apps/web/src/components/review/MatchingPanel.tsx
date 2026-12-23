"use client";

import { useState } from "react";
import { EmptyNote } from "@/components/prism/Panel";
import { Status } from "@/components/prism/Status";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, CatalogProduct } from "@/lib/api";
import { humanize, Tone } from "@/lib/present";
import { SHOWCASE_MODE } from "@/showcase/config";
import type { EntityMatching, Match } from "./types";

const matchTone = (status?: string): Tone =>
  status === "confident" || status === "manual" ? "success" : status === "ambiguous" || status === "conflict" ? "warning" : "danger";

function MatchRow({ title, match }: { title: string; match: Match }) {
  return (
    <li className="px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[12.5px] text-muted-foreground">{title}</p>
          <p className="text-[14px] font-medium">{match.selected_display ?? "No match"}</p>
        </div>
        <Status tone={matchTone(match.status)}>{humanize(match.status ?? "unmatched")}</Status>
      </div>
      {match.explanation ? <p className="mt-1 text-[12.5px] text-muted-foreground">{match.explanation}</p> : null}
      {match.candidates?.length ? (
        <ul className="mt-1.5 text-[12.5px] text-muted-foreground">
          {match.candidates.slice(0, 4).map((candidate, index) => (
            <li key={index} className="flex justify-between gap-3">
              <span>{candidate.display_name}</span>
              <span className="font-mono">{candidate.score?.toFixed(2)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

export function MatchingPanel({ matching }: { matching: EntityMatching | null }) {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<CatalogProduct[] | null>(null);
  const [error, setError] = useState("");

  async function search(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    try {
      let { items } = await api.catalogProducts({ q: query, page: 1 });
      // The recording holds one unfiltered answer, so the search narrows it here.
      if (SHOWCASE_MODE) items = items.filter((item) => `${item.name} ${item.sku ?? ""}`.toLowerCase().includes(query.toLowerCase()));
      setHits(items);
    } catch {
      setError("The catalogue could not be searched.");
    }
  }

  return (
    <>
      {matching ? (
        <ul className="divide-y">
          {matching.supplier ? <MatchRow title="Supplier" match={matching.supplier} /> : null}
          {matching.line_items?.map((match, index) => (
            <MatchRow key={index} title={`Line ${(match.line_index ?? index) + 1}`} match={match} />
          ))}
        </ul>
      ) : (
        <EmptyNote>Matching has not run for this document. It needs a synced catalogue.</EmptyNote>
      )}
      <form onSubmit={search} className="flex gap-2 border-t px-4 py-3">
        <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search the product catalogue" aria-label="Search the product catalogue" className="h-8.5" />
        <Button type="submit" variant="outline" size="sm" className="h-8.5">Search</Button>
      </form>
      {error ? <p role="alert" className="px-4 pb-3 text-[13px] text-danger">{error}</p> : null}
      {hits ? (
        <ul className="px-4 pb-3 text-[13px]">
          {hits.map((hit) => (
            <li key={hit.id} className="flex justify-between gap-3 py-1">
              <span>{hit.name}</span>
              <span className="font-mono text-muted-foreground">{hit.sku ?? hit.mpn}</span>
            </li>
          ))}
          {!hits.length ? <li className="text-muted-foreground">No products match.</li> : null}
        </ul>
      ) : null}
    </>
  );
}
