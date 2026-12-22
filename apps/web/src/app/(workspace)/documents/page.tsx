"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, DocumentRow } from "@/lib/api";
import { writeControlProps } from "@/showcase/config";

export default function DocumentsPage() {
  const [items, setItems] = useState<DocumentRow[]>([]);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [message, setMessage] = useState("");

  async function load() {
    const data = await api.documents({ q, status: status || undefined });
    setItems(data.items);
  }

  useEffect(() => {
    load().catch(() => setMessage("Failed to load documents."));
    // Initial list only; explicit Apply uses current filters via load().
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onUpload(file: File) {
    setMessage("");
    const doc = await api.upload(file);
    setMessage(
      doc.status === "duplicate"
        ? `Duplicate detected (SHA-256 ${doc.content_sha256.slice(0, 12)}…).`
        : `Uploaded ${doc.filename} (${doc.status}).`,
    );
    await load();
  }

  return (
    <div>
      <PageHeader
        title="Documents"
        subtitle="Upload, search and inspect tenant-scoped documents."
        actions={
          <label className="px-3 py-2 rounded-[6px] text-white text-[13px] cursor-pointer has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-50"
            title={writeControlProps.title} style={{ background: "var(--accent)" }}>
            Upload
            <input
              {...writeControlProps}
              type="file"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onUpload(file).catch(() => setMessage("Upload failed."));
              }}
            />
          </label>
        }
      />
      <div className="prism-card p-3 mb-3 flex gap-2">
        <input
          placeholder="Search filename or hash"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          className="flex-1 border rounded-[6px] px-3 py-2"
          style={{ borderColor: "var(--border)" }}
        />
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="border rounded-[6px] px-3 py-2"
          style={{ borderColor: "var(--border)" }}
        >
          <option value="">All statuses</option>
          <option value="ready">ready</option>
          <option value="queued">queued</option>
          <option value="processing">processing</option>
          <option value="duplicate">duplicate</option>
          <option value="failed">failed</option>
        </select>
        <button
          type="button"
          className="px-3 py-2 border rounded-[6px]"
          style={{ borderColor: "var(--border)" }}
          onClick={() => load().catch(() => setMessage("Search failed."))}
        >
          Apply
        </button>
      </div>
      {message ? <p className="mb-3 text-[13px]">{message}</p> : null}
      <div className="prism-card overflow-hidden">
        <table className="prism-table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Status</th>
              <th>Bytes</th>
              <th>SHA-256</th>
              <th>Sample?</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((doc) => (
              <tr key={doc.id}>
                <td>{doc.filename}</td>
                <td>{doc.status}</td>
                <td className="tabular-nums">{doc.byte_size.toLocaleString()}</td>
                <td className="font-mono text-[12px]">{doc.content_sha256.slice(0, 16)}…</td>
                <td>{doc.is_sample ? "yes" : "no"}</td>
                <td>
                  <Link href={`/documents/${doc.id}`} className="text-[color:var(--accent)]">
                    Open
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}