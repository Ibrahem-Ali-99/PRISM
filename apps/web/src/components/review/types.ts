export type Box = { x0: number; y0: number; x1: number; y1: number };

export type ReviewField = {
  value?: string;
  raw?: string;
  normalized?: string;
  confidence?: number | null;
  confidence_basis?: string;
  source?: { page?: number; bbox?: Box; text_excerpt?: string; provider?: string };
  validation_errors?: string[];
};

export type ReviewLineItem = {
  sku?: string;
  description?: string;
  qty?: number | string;
  quantity?: number | string;
  unit_price?: number | string;
  line_total?: number | string | null;
  confidence?: number | null;
  confidence_basis?: string;
};

export type ReviewPayload = {
  fields?: Record<string, ReviewField>;
  line_items?: ReviewLineItem[];
  entity_matching?: EntityMatching | null;
  document_type?: string;
  extraction_method?: string;
  validation_errors?: string[];
  processing_error?: string;
  approval_readiness?: { reasons?: string[] };
  processing?: { providers_used?: string[]; primary_method?: string; scan_source?: boolean } | null;
  history?: { kind?: string; version?: number; notes?: string }[];
  source?: string;
  corrected?: boolean;
  needs_review?: boolean;
};

export type Match = {
  status?: string;
  selected_display?: string;
  explanation?: string;
  confidence?: number;
  line_index?: number;
  candidates?: { display_name?: string; score?: number }[];
};

export type EntityMatching = { supplier?: Match; line_items?: Match[] };

export type Highlight = { key: string; label: string; page: number; bbox: Box };
