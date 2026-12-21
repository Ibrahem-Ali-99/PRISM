"use client";

import { Suspense, useEffect, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { LoadingState } from "@/components/LoadingState";
import { PageHeader } from "@/components/PageHeader";
import { ReviewField, ReviewLineItem, ReviewWorkspace } from "@/components/ReviewWorkspace";
import { api, CatalogProduct, DocumentRow } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { useDocumentPreview } from "@/hooks/useDocumentPreview";

function ExtractionReviewInner() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const initialPanel = (searchParams.get("panel") as "fields" | "lines" | "matching") || "fields";
  const [doc, setDoc] = useState<DocumentRow | null>(null);
  const [fields, setFields] = useState<Record<string, ReviewField>>({});
  const [lineItems, setLineItems] = useState<ReviewLineItem[]>([]);
  const [activeField, setActiveField] = useState<string | null>(null);
  const [saved, setSaved] = useState("");
  const [versions, setVersions] = useState<{ version: number; extraction_method: string }[]>([]);
  const [entityMatching, setEntityMatching] = useState<Record<string, unknown> | null>(null);
  const [catalogSearch, setCatalogSearch] = useState("");
  const [catalogHits, setCatalogHits] = useState<CatalogProduct[]>([]);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    api
      .document(params.id)
      .then(async (d) => {
        setDoc(d);
        const payload = (d.review_payload ?? {}) as {
          fields?: Record<string, ReviewField>;
          line_items?: ReviewLineItem[];
          entity_matching?: Record<string, unknown>;
        };
        setFields(payload.fields ?? {});
        setLineItems(payload.line_items ?? []);
        setEntityMatching(payload.entity_matching ?? null);
        const token = getToken();
        const verRes = await fetch(`/api/v1/documents/${d.id}/extractions`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (verRes.ok) {
          setVersions(await verRes.json());
        }
      })
      .catch(() => setLoadError("Document could not be loaded."));
  }, [params.id]);

  const previewUrl = useDocumentPreview(doc);

  async function saveReview() {
    if (!doc) return;
    await fetch(`/api/v1/documents/${doc.id}/review`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${getToken()}`,
      },
      body: JSON.stringify({ fields, line_items: lineItems, notes: "Reviewer correction saved" }),
    });
    setSaved("Corrections saved.");
  }

  if (loadError) {
    return <p className="text-[color:var(--danger)]">{loadError}</p>;
  }
  if (!doc) return <LoadingState label="Loading review workspace" />;

  return (
    <div>
      <PageHeader title="Document review" subtitle={doc.filename} />
      {saved ? <p className="mb-3 text-[13px] text-[color:var(--success)]">{saved}</p> : null}
      <ReviewWorkspace
        doc={doc}
        previewUrl={previewUrl}
        fields={fields}
        setFields={setFields}
        lineItems={lineItems}
        setLineItems={setLineItems}
        entityMatching={entityMatching}
        catalogSearch={catalogSearch}
        setCatalogSearch={setCatalogSearch}
        catalogHits={catalogHits}
        onSearchCatalog={() => api.catalogProducts({ q: catalogSearch, page: 1 }).then((r) => setCatalogHits(r.items))}
        activeField={activeField}
        setActiveField={setActiveField}
        versions={versions}
        initialPanel={initialPanel}
        footer={
          <>
            <button
              type="button"
              className="px-3 py-2 border rounded-[6px] text-[13px]"
              onClick={() => api.runEntityMatching(doc.id).then(setEntityMatching)}
            >
              Run entity matching
            </button>
            {!doc.is_sample ? (
              <button
                type="button"
                className="px-3 py-2 border rounded-[6px] text-[13px]"
                onClick={() =>
                  fetch(`/api/v1/documents/${doc.id}/reprocess`, {
                    method: "POST",
                    headers: { Authorization: `Bearer ${getToken()}` },
                  }).then(() => setSaved("Reprocessing queued."))
                }
              >
                Reprocess
              </button>
            ) : null}
            <button
              type="button"
              className="px-3 py-2 text-white rounded-[6px] text-[13px]"
              style={{ background: "var(--accent)" }}
              onClick={() => saveReview().catch(() => setSaved("Save failed."))}
            >
              Save corrections
            </button>
          </>
        }
      />
    </div>
  );
}

export default function ExtractionReviewClient() {
  return (
    <Suspense fallback={<LoadingState label="Loading review workspace" />}>
      <ExtractionReviewInner />
    </Suspense>
  );
}