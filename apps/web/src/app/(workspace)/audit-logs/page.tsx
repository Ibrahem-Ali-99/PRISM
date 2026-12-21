"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api } from "@/lib/api";

export default function AuditLogsPage() {
  const [events, setEvents] = useState<Awaited<ReturnType<typeof api.audit>>>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.audit()
      .then(setEvents)
      .catch(() => setError("Audit log access requires admin/reviewer role."));
  }, []);

  return (
    <div>
      <PageHeader title="Audit Logs" subtitle="Immutable operational events recorded by the API." />
      {error ? <p className="text-[13px] text-[color:var(--danger)] mb-3">{error}</p> : null}
      <div className="prism-card overflow-hidden">
        <table className="prism-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Action</th>
              <th>Resource</th>
              <th>ID</th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.id}>
                <td className="tabular-nums">{new Date(event.created_at).toLocaleString()}</td>
                <td>{event.action}</td>
                <td>{event.resource_type}</td>
                <td className="font-mono text-[12px]">{event.resource_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}