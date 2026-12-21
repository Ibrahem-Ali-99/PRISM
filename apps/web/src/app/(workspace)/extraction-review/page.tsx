"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, DocumentRow } from "@/lib/api";

export default function ExtractionReviewIndexPage() {
  const [items, setItems] = useState<DocumentRow[]>([]);

  useEffect(() => {
    api.documents().then((data) => setItems(data.items));
  }, []);

  return (
    <div>
      <PageHeader
        title="Extraction Review"
        subtitle="Select a document to review structured fields and line items."
      />
      <div className="prism-card overflow-hidden">
        <table className="prism-table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Status</th>
              <th>Pipeline</th>
              <th>Review</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((doc) => (
              <tr key={doc.id}>
                <td>{doc.filename}</td>
                <td>{doc.status}</td>
                <td>
                  {doc.is_sample
                    ? "sample fixture"
                    : String((doc.review_payload as { extraction_method?: string })?.extraction_method ?? "—")}
                </td>
                <td>
                  {(doc.review_payload as { needs_review?: boolean })?.needs_review ? "yes" : "no"}
                </td>
                <td>
                  <Link href={`/extraction-review/${doc.id}`}>Review</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}