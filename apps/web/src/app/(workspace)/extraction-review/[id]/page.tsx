import { showcaseDocumentIds } from "@/showcase/static-params";
import ExtractionReviewClient from "./ExtractionReviewClient";

export function generateStaticParams() {
  return showcaseDocumentIds().map((id) => ({ id }));
}

export default function ExtractionReviewPage() {
  return <ExtractionReviewClient />;
}