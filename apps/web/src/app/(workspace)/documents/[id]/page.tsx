import { showcaseDocumentIds } from "@/showcase/static-params";
import DocumentDetailClient from "./DocumentDetailClient";

export function generateStaticParams() {
  return showcaseDocumentIds().map((id) => ({ id }));
}

export default function DocumentDetailPage() {
  return <DocumentDetailClient />;
}