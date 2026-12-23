"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { setToken } from "@/lib/auth";
import { Logo } from "@/components/brand/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PreviewFooter } from "@/components/preview/PreviewFooter";
import { SHOWCASE_MODE } from "@/showcase/config";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState(SHOWCASE_MODE ? "sarah.mitchell@northfield.example.com" : "");
  const [password, setPassword] = useState("");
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
    <div className="flex min-h-screen flex-col">
    <div className="grid flex-1 lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-sidebar p-12 text-sidebar-foreground lg:flex">
        <Link href="/"><Logo tone="light" /></Link>
        <div className="max-w-md">
          <p className="text-[28px] leading-9 font-semibold text-white">Invoices checked against what was ordered and received.</p>
          <p className="mt-3 text-[14px]">Review, approval and ERP authorization are separate steps, each done by a person.</p>
        </div>
        <p className="text-[12.5px]">Supplier invoices, purchase orders and goods receipts.</p>
      </aside>
      <main className="flex items-center justify-center p-6">
        <form onSubmit={onSubmit} className="w-full max-w-sm">
          <Link href="/" className="mb-8 inline-block lg:hidden"><Logo /></Link>
          <h1 className="text-[24px] font-semibold tracking-[-0.015em]">Sign in</h1>
          <p className="mt-1 text-[13.5px] text-muted-foreground">Access your workspace.</p>
          <label htmlFor="email" className="mt-6 block text-[13px] font-medium">Email</label>
          <Input id="email" type="email" autoComplete="username" className="mt-1 bg-card" value={email} onChange={(e) => setEmail(e.target.value)} />
          <label htmlFor="password" className="mt-4 block text-[13px] font-medium">Password</label>
          <Input id="password" type="password" autoComplete="current-password" className="mt-1 bg-card" value={password} onChange={(e) => setPassword(e.target.value)} />
          {error ? <p role="alert" className="mt-3 text-[13px] text-danger">{error}</p> : null}
          <Button type="submit" className="mt-6 w-full" disabled={loading}>{loading ? "Signing in…" : "Sign in"}</Button>
        </form>
      </main>
    </div>
    <PreviewFooter />
    </div>
  );
}
