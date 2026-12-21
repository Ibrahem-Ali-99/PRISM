"use client";

import { useEffect, useState } from "react";
import { DocumentRow } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { isShowcaseClient } from "@/showcase/config";
import { showcasePreviewUrl } from "@/showcase/preview";

export function useDocumentPreview(doc: DocumentRow | null | undefined): string | null {
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!doc) {
      setPreviewUrl(null);
      return;
    }

    let objectUrl: string | undefined;

    (async () => {
      if (isShowcaseClient()) {
        setPreviewUrl(await showcasePreviewUrl(doc.id, doc.filename, doc.content_type));
        return;
      }
      const token = getToken();
      const response = await fetch(`/api/v1/documents/${doc.id}/preview`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (response.ok) {
        objectUrl = URL.createObjectURL(await response.blob());
        setPreviewUrl(objectUrl);
      } else {
        setPreviewUrl(null);
      }
    })().catch(() => setPreviewUrl(null));

    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
    // Primitive fields intentionally listed — avoids resetting blob URLs when parent re-renders.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [doc?.id, doc?.filename, doc?.content_type]);

  return previewUrl;
}