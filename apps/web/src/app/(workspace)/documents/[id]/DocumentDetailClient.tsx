"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { PageHeader } from "@/components/PageHeader";
import { api, DocumentRow } from "@/lib/api";
import { useDocumentPreview } from "@/hooks/useDocumentPreview";

export default function DocumentDetailClient() {
  const params = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentRow | null>(null);
  useEffect(() => {
    api.document(params.id).then(setDoc).catch(() => setDoc(null));
  }, [params.id]);

  const previewUrl = useDocumentPreview(doc);

  if (!doc) return <p className="text-[13px]">Loading…</p>;

  return (
    <div>
      <PageHeader
        title={doc.filename}
        subtitle={`Status: ${doc.status}${doc.is_sample ? " · sample fixture" : ""}`}
        actions={<Link href={`/extraction-review/${doc.id}`}>Open extraction review</Link>}
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="prism-card p-3 min-h-[480px]">
          <p className="text-[12px] uppercase tracking-[0.05em] text-[color:var(--text-muted)] mb-2">Preview</p>
          {previewUrl && doc.content_type === "application/pdf" ? (
            <iframe src={previewUrl} className="w-full h-[520px] border" title="Document preview" />
          ) : (
            <p className="text-[13px] text-[color:var(--text-muted)]">Preview not available in this view.</p>
          )}
        </div>
        <div className="prism-card p-4 text-[12px] font-mono whitespace-pre-wrap max-h-[560px] overflow-auto">
          {JSON.stringify(doc.review_payload ?? { note: "No review payload yet." }, null, 2)}
        </div>
      </div>
    </div>
  );
}