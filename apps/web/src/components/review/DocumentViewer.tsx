"use client";

import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import { ChevronLeft, ChevronRight, ExternalLink, Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Highlight } from "./types";

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3];

/**
 * Renders the source document itself, so zoom, paging and highlights behave the same in every browser.
 * Highlight boxes are in PDF points measured from the top left of the page.
 */
export function DocumentViewer({
  url,
  isImage,
  highlights,
  activeKey,
  onSelect,
}: {
  url: string | null;
  isImage: boolean;
  highlights: Highlight[];
  activeKey: string | null;
  onSelect: (key: string) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const [size, setSize] = useState<{ width: number; height: number; scale: number } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setPdf(null);
    setPage(1);
    setSize(null);
    setFailed(false);
    if (!url || isImage) return;
    let cancelled = false;
    let destroy: (() => void) | undefined;
    (async () => {
      const pdfjs = await import("pdfjs-dist");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
      const task = pdfjs.getDocument({ url, isEvalSupported: false });
      destroy = () => void task.destroy();
      const loaded = await task.promise;
      if (!cancelled) setPdf(loaded);
    })().catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      destroy?.();
    };
  }, [url, isImage]);

  useEffect(() => {
    if (!pdf || !width) return;
    let cancelled = false;
    let cancel: (() => void) | undefined;
    (async () => {
      const current = await pdf.getPage(page);
      const fit = width / current.getViewport({ scale: 1 }).width;
      const viewport = current.getViewport({ scale: fit * zoom });
      const target = canvas.current;
      if (cancelled || !target) return;
      const ratio = window.devicePixelRatio || 1;
      target.width = Math.floor(viewport.width * ratio);
      target.height = Math.floor(viewport.height * ratio);
      setSize({ width: viewport.width, height: viewport.height, scale: fit * zoom });
      const task = current.render({
        canvasContext: target.getContext("2d")!,
        viewport,
        transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
      });
      cancel = () => task.cancel();
      await task.promise;
    })().catch((error) => error?.name !== "RenderingCancelledException" && !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      cancel?.();
    };
  }, [pdf, page, zoom, width]);

  // Keep the selected value in view when the page is zoomed or scrolled.
  useEffect(() => {
    const target = highlights.find((item) => item.key === activeKey);
    if (!target) return;
    setPage(target.page);
    const element = frame.current?.parentElement;
    if (!element || !size) return;
    const top = target.bbox.y0 * size.scale;
    const visible = top >= element.scrollTop && target.bbox.y1 * size.scale <= element.scrollTop + element.clientHeight - 24;
    if (!visible) element.scrollTo({ top: Math.max(top - element.clientHeight / 3, 0), behavior: "smooth" });
  }, [activeKey, highlights, size]);

  const pages = pdf?.numPages ?? 1;
  const step = (direction: 1 | -1) => {
    const next = ZOOMS[ZOOMS.indexOf(zoom) + direction];
    if (next) setZoom(next);
  };

  return (
    <section aria-label="Source document" className="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
      <div className="flex h-11 shrink-0 items-center gap-1 border-b px-2">
        <h2 className="mr-auto px-2 text-[13.5px] font-semibold max-sm:sr-only">Source document</h2>
        {!isImage ? (
          <>
            <Button variant="ghost" size="icon" className="size-8" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              <ChevronLeft />
            </Button>
            <span className="whitespace-nowrap text-[12.5px] tabular-nums">{page} of {pages}</span>
            <Button variant="ghost" size="icon" className="size-8" aria-label="Next page" disabled={page >= pages} onClick={() => setPage(page + 1)}>
              <ChevronRight />
            </Button>
            <span className="mx-1 h-5 w-px bg-border" />
          </>
        ) : null}
        <Button variant="ghost" size="icon" className="size-8" aria-label="Zoom out" disabled={zoom === ZOOMS[0]} onClick={() => step(-1)}>
          <ZoomOut />
        </Button>
        <span className="w-11 text-center text-[12.5px] tabular-nums">{Math.round(zoom * 100)}%</span>
        <Button variant="ghost" size="icon" className="size-8" aria-label="Zoom in" disabled={zoom === ZOOMS[ZOOMS.length - 1]} onClick={() => step(1)}>
          <ZoomIn />
        </Button>
        <Button variant="ghost" size="icon" className="size-8" aria-label="Fit to width" onClick={() => setZoom(1)}>
          <Maximize2 />
        </Button>
        {url ? (
          <Button asChild variant="ghost" size="icon" className="size-8">
            <a href={url} target="_blank" rel="noreferrer" aria-label="Open the file in a new tab">
              <ExternalLink />
            </a>
          </Button>
        ) : null}
      </div>
      <div className="max-h-[60vh] min-h-0 overflow-auto bg-[#dfe3eb] p-3 xl:max-h-none xl:flex-1">
        <div ref={frame} className="w-full">
          {!url ? <p className="p-4 text-[13px] text-muted-foreground">No preview is available for this document.</p> : null}
          {failed ? <p className="p-4 text-[13px] text-danger">The preview could not be displayed. Open the file in a new tab.</p> : null}
          {url && isImage ? (
            /* eslint-disable-next-line @next/next/no-img-element -- blob and static URLs */
            <img src={url} alt="Source document" style={{ width: `${zoom * 100}%`, maxWidth: "none" }} />
          ) : null}
          {url && !isImage && !failed ? (
            <>
              {!size ? <Skeleton className="aspect-[1/1.414] w-full bg-card" /> : null}
              <div className="relative mx-auto bg-white shadow-sm" style={size ? { width: size.width, height: size.height } : { height: 0 }}>
                <canvas ref={canvas} className="block h-full w-full" aria-label={`Page ${page}`} role="img" />
                {size
                  ? highlights
                      .filter((item) => item.page === page)
                      .map((item) => (
                        <button
                          key={item.key}
                          type="button"
                          aria-label={`Select ${item.label}`}
                          aria-pressed={item.key === activeKey}
                          title={item.label}
                          onClick={() => onSelect(item.key)}
                          className="absolute rounded-[3px] border border-brand/40 hover:bg-brand/10 aria-pressed:border-2 aria-pressed:border-brand aria-pressed:bg-brand/15"
                          style={{
                            left: item.bbox.x0 * size.scale - 3,
                            top: item.bbox.y0 * size.scale - 2,
                            width: (item.bbox.x1 - item.bbox.x0) * size.scale + 6,
                            height: (item.bbox.y1 - item.bbox.y0) * size.scale + 4,
                          }}
                        />
                      ))
                  : null}
              </div>
            </>
          ) : null}
        </div>
      </div>
      <p className="border-t px-4 py-1.5 text-[12px] text-muted-foreground">
        {highlights.length
          ? "Outlined areas are recorded source positions. Select one to see its value."
          : "No source positions were recorded for this document, so nothing is highlighted."}
      </p>
    </section>
  );
}
