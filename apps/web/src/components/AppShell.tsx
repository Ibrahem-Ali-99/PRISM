"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { MAIN_NAV } from "@/config/navigation";
import { SHOWCASE_MODE } from "@/showcase/config";
import { clearToken, getToken, setToken } from "@/lib/auth";
import { api } from "@/lib/api";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [userLabel, setUserLabel] = useState("");

  useEffect(() => {
    if (SHOWCASE_MODE && !getToken()) {
      setToken("showcase-recorded-session");
    }
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api.me()
      .then((me) => setUserLabel(`${me.full_name} · ${me.role}`))
      .catch(() => router.replace("/login"));
  }, [router]);

  return (
    <div className="min-h-screen grid" style={{ gridTemplateColumns: "240px 1fr" }}>
      <aside style={{ background: "var(--sidebar)", color: "var(--sidebar-text)" }}>
        <div className="px-4 py-5 border-b border-white/10">
          <div className="text-[11px] uppercase tracking-[0.12em] text-white/60">PRISM</div>
          <div className="text-[15px] font-semibold text-white mt-1">Document Operations</div>
        </div>
        <nav className="p-2 flex flex-col gap-0.5 text-[13px]">
          {MAIN_NAV.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className="px-3 py-2 rounded-[6px]"
                style={{
                  background: active ? "var(--sidebar-active)" : "transparent",
                  color: active ? "#fff" : "var(--sidebar-text)",
                }}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <div className="min-w-0">
        <header
          className="h-12 px-5 border-b flex items-center justify-between"
          style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        >
          <div className="text-[13px] text-[color:var(--text-muted)]">Enterprise workspace</div>
          <div className="flex items-center gap-3 text-[13px]">
            <span className="text-[color:var(--text-muted)]">{userLabel}</span>
            <button
              type="button"
              className="px-3 py-1.5 border rounded-[6px]"
              style={{ borderColor: "var(--border)" }}
              onClick={() => {
                clearToken();
                router.push("/login");
              }}
            >
              Sign out
            </button>
          </div>
        </header>
        <main className="p-5">{children}</main>
      </div>
    </div>
  );
}