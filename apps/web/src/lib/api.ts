import { clearToken, getToken } from "./auth";
import { isShowcaseClient } from "@/showcase/config";
import { showcaseRequest } from "@/showcase/transport";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (isShowcaseClient()) {
    return showcaseRequest<T>(path, init);
  }
  const token = getToken();
  const headers = new Headers(init?.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init?.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  if (response.status === 401) clearToken();
  if (!response.ok) {
    const text = await response.text();
    throw new ApiError(text || response.statusText, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<{ email: string; role: string; full_name: string }>("/api/v1/auth/me"),
  overview: () =>
    request<{
      documents_total: number;
      documents_ready: number;
      documents_processing: number;
      documents_failed: number;
      documents_duplicate: number;
      jobs_pending: number;
      jobs_running: number;
      audit_events_24h: number;
    }>("/api/v1/metrics/overview"),
  documents: (params?: { q?: string; status?: string; page?: number }) => {
    const query = new URLSearchParams();
    if (params?.q) query.set("q", params.q);
    if (params?.status) query.set("status", params.status);
    if (params?.page) query.set("page", String(params.page));
    const suffix = query.toString() ? `?${query}` : "";
    return request<{ items: DocumentRow[]; total: number }>(`/api/v1/documents${suffix}`);
  },
  document: (id: string) => request<DocumentRow>(`/api/v1/documents/${id}`),
  documentExtractions: (id: string) =>
    request<{ version: number; extraction_method: string }[]>(`/api/v1/documents/${id}/extractions`),
  saveReview: (id: string, review: { fields: unknown; line_items: unknown; notes: string }) =>
    request<unknown>(`/api/v1/documents/${id}/review`, { method: "PATCH", body: JSON.stringify(review) }),
  reprocess: (id: string) => request<unknown>(`/api/v1/documents/${id}/reprocess`, { method: "POST" }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentRow>("/api/v1/documents/upload", { method: "POST", body: form });
  },
  audit: () =>
    request<
      { id: string; action: string; resource_type: string; resource_id: string; created_at: string }[]
    >("/api/v1/audit"),
  catalogSuppliers: (params?: { q?: string; page?: number }) => {
    const query = new URLSearchParams();
    if (params?.q) query.set("q", params.q);
    if (params?.page) query.set("page", String(params.page));
    const suffix = query.toString() ? `?${query}` : "";
    return request<{ items: CatalogSupplier[]; total: number }>(`/api/v1/catalog/suppliers${suffix}`);
  },
  catalogProducts: (params?: { q?: string; page?: number }) => {
    const query = new URLSearchParams();
    if (params?.q) query.set("q", params.q);
    if (params?.page) query.set("page", String(params.page));
    const suffix = query.toString() ? `?${query}` : "";
    return request<{ items: CatalogProduct[]; total: number }>(`/api/v1/catalog/products${suffix}`);
  },
  catalogSyncRuns: () => request<CatalogSyncRun[]>("/api/v1/catalog/sync/runs"),
  syncOdooCatalog: () =>
    request<CatalogSyncRun>("/api/v1/catalog/sync/odoo", { method: "POST" }),
  runEntityMatching: (documentId: string) =>
    request<Record<string, unknown>>(`/api/v1/documents/${documentId}/entity-matching/run`, {
      method: "POST",
    }),
  syncOdooPurchases: () =>
    request<PurchaseSyncRun>("/api/v1/purchases/sync/odoo", { method: "POST" }),
  runReconciliation: (documentId: string) =>
    request<ReconciliationRun>(`/api/v1/reconciliation/documents/${documentId}/run`, { method: "POST" }),
  reconciliationWorkspace: (documentId: string) =>
    request<ReconciliationWorkspace>(`/api/v1/reconciliation/documents/${documentId}/workspace`),
  exceptions: (params?: { severity?: string; status?: string }) => {
    const query = new URLSearchParams();
    if (params?.severity) query.set("severity", params.severity);
    if (params?.status) query.set("status", params.status);
    const suffix = query.toString() ? `?${query}` : "";
    return request<ReconException[]>(`/api/v1/exceptions${suffix}`);
  },
  assignException: (id: string, assignedTo: string) =>
    request<ReconException>(`/api/v1/exceptions/${id}/assign`, {
      method: "PATCH",
      body: JSON.stringify({ assigned_to: assignedTo }),
    }),
  resolveException: (id: string, note: string) =>
    request<ReconException>(`/api/v1/exceptions/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ note, action: "resolved" }),
    }),
  integrationStatus: () =>
    request<Record<string, unknown>>("/api/v1/integrations/status"),
  syncIntegrationCatalog: () =>
    request<Record<string, unknown>>("/api/v1/integrations/sync/catalog", { method: "POST" }),
  syncIntegrationPurchases: () =>
    request<Record<string, unknown>>("/api/v1/integrations/sync/purchases", { method: "POST" }),
  syncIntegrationVendorBills: () =>
    request<Record<string, unknown>>("/api/v1/integrations/sync/vendor-bills", { method: "POST" }),
  erpOperations: () => request<ErpOperation[]>("/api/v1/integrations/erp-operations"),
  authorizeErpOperation: (id: string) =>
    request<Record<string, unknown>>(`/api/v1/integrations/erp-operations/${id}/authorize`, { method: "POST" }),
  retryErpOperation: (id: string) =>
    request<Record<string, unknown>>(`/api/v1/integrations/erp-operations/${id}/retry`, { method: "POST" }),
  submitApproval: (reconciliationRunId: string) =>
    request<Record<string, string>>(`/api/v1/approvals/reconciliation-runs/${reconciliationRunId}/submit`, {
      method: "POST",
    }),
  approveReconciliation: (approvalId: string) =>
    request<Record<string, string>>(`/api/v1/approvals/${approvalId}/approve`, { method: "POST" }),
  listApprovals: (params?: { status?: string }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    const suffix = query.toString() ? `?${query}` : "";
    return request<{ items: ApprovalRow[]; total: number }>(`/api/v1/approvals${suffix}`);
  },
  benchmarkLab: () =>
    request<{
      artifacts_available: Record<string, boolean>;
      summaries: Record<string, unknown>;
      frozen_config: Record<string, unknown> | null;
      note: string;
    }>("/api/v1/benchmarks/lab"),
  benchmarkArtifact: (key: string) =>
    request<Record<string, unknown>>(`/api/v1/benchmarks/artifact/${key}`),
  healthOperations: () =>
    request<{
      redis_ok: boolean;
      celery_workers: number;
      async_ready: boolean;
      redis_error?: string;
      celery_error?: string;
    }>("/health/operations"),
};

export type CatalogSupplier = {
  id: string;
  name: string;
  normalized_name: string;
  erp_external_id: string | null;
  erp_freshness_at: string | null;
  is_active: boolean;
};

export type CatalogProduct = {
  id: string;
  name: string;
  sku: string | null;
  mpn: string | null;
  uom_code: string | null;
  specs: Record<string, unknown> | null;
  erp_external_id: string | null;
  erp_freshness_at: string | null;
};

export type CatalogSyncRun = {
  id: string;
  source: string;
  status: string;
  records_seen: number;
  records_upserted: number;
  error_message: string | null;
};

export type PurchaseSyncRun = CatalogSyncRun;

export type ReconciliationRun = {
  id: string;
  supplier_invoice_id: string;
  status: string;
  outcome: string | null;
  duration_ms: number | null;
  result_payload: Record<string, unknown> | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
};

export type ReconciliationWorkspace = {
  invoice: Record<string, string>;
  purchase_order: Record<string, unknown> | null;
  goods_receipts: Record<string, unknown>[];
  latest_run: ReconciliationRun | null;
  tolerance_policy: { version: number; config: Record<string, unknown> };
};

export type ErpOperation = {
  id: string;
  operation_type: string;
  status: string;
  idempotency_key: string;
  erp_external_id: string | null;
  attempts: number;
  last_error: string | null;
  sync_authorized_at: string | null;
  created_at: string;
  finished_at: string | null;
};

export type ReconException = {
  id: string;
  reconciliation_run_id: string;
  supplier_invoice_id: string;
  reason_code: string;
  severity: string;
  workflow_status: string;
  line_index: number | null;
  message: string;
  expected_values: Record<string, unknown> | null;
  observed_values: Record<string, unknown> | null;
  assigned_to: string | null;
  created_at: string;
};

export type ApprovalRow = {
  id: string;
  status: string;
  supplier_invoice_id: string;
  reconciliation_run_id: string;
  reviewer_user_id: string;
  approver_user_id: string | null;
  submitted_at: string;
  decided_at: string | null;
};

export type DocumentRow = {
  id: string;
  filename: string;
  content_type: string;
  content_sha256: string;
  byte_size: number;
  status: string;
  is_sample: boolean;
  review_payload: Record<string, unknown> | null;
  created_at: string;
};