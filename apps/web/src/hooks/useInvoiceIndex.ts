"use client";

import { useEffect, useState } from "react";
import { api, DocumentRow } from "@/lib/api";

export type InvoiceRef = { document: DocumentRow; number: string; total: string; currency: string };

/** Invoices are only reachable through a document's reconciliation view, so ask for a bounded number of them. */
export function useInvoiceIndex() {
  const [index, setIndex] = useState<Record<string, InvoiceRef>>({});

  useEffect(() => {
    let live = true;
    api
      .documents()
      .then(async ({ items }) => {
        const found = await Promise.all(
          items
            .filter((doc) => doc.status === "ready")
            .slice(0, 25)
            .map((doc) =>
              api.reconciliationWorkspace(doc.id).then(
                ({ invoice }) => [invoice.id, { document: doc, number: invoice.number, total: invoice.grand_total, currency: invoice.currency }] as const,
                () => null,
              ),
            ),
        );
        if (live) setIndex(Object.fromEntries(found.filter((entry) => entry !== null)));
      })
      .catch(() => undefined); // Records then show their identifiers instead of names.
    return () => {
      live = false;
    };
  }, []);

  return index;
}
