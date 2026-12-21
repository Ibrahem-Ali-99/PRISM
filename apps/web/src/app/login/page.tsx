"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { setToken } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("admin@prism-demo.example.com");
  const [password, setPassword] = useState("ChangeMe123!");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const { access_token } = await api.login(email, password);
      setToken(access_token);
      router.push("/overview");
    } catch {
      setError("Invalid credentials or API unavailable.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen grid place-items-center p-6" style={{ background: "var(--bg)" }}>
      <form onSubmit={onSubmit} className="prism-card w-full max-w-[420px] p-6">
        <div className="text-[11px] uppercase tracking-[0.12em] text-[color:var(--text-muted)]">PRISM</div>
        <h1 className="mt-1 text-[22px] font-semibold">Sign in</h1>
        <p className="mt-1 text-[13px] text-[color:var(--text-muted)]">
          Access your tenant workspace. Dev seed users are documented in PRISM_STATUS.md.
        </p>
        <label className="block mt-5 text-[12px] font-medium">Email</label>
        <input
          className="mt-1 w-full border rounded-[6px] px-3 py-2"
          style={{ borderColor: "var(--border)" }}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <label className="block mt-4 text-[12px] font-medium">Password</label>
        <input
          type="password"
          className="mt-1 w-full border rounded-[6px] px-3 py-2"
          style={{ borderColor: "var(--border)" }}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error ? <p className="mt-3 text-[13px] text-[color:var(--danger)]">{error}</p> : null}
        <button
          type="submit"
          disabled={loading}
          className="mt-5 w-full rounded-[6px] px-3 py-2 text-white text-[13px] font-medium"
          style={{ background: "var(--accent)" }}
        >
          {loading ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}