"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppSidebar } from "@/components/dashboard/app-sidebar";
import { Me } from "@/components/dashboard/nav-user";
import { SiteHeader } from "@/components/dashboard/site-header";
import { PreviewFooter } from "@/components/preview/PreviewFooter";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { api } from "@/lib/api";
import { clearToken, getToken, setToken } from "@/lib/auth";
import { SHOWCASE_MODE } from "@/showcase/config";

/** Layout from the shadcn dashboard-01 block: inset sidebar, site header, content. */
export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    if (SHOWCASE_MODE && !getToken()) {
      setToken("preview-session");
    }
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api.me()
      .then(setMe)
      .catch(() => router.replace("/login"));
  }, [router]);

  return (
    <TooltipProvider>
      <SidebarProvider style={{ "--sidebar-width": "16rem" } as React.CSSProperties}>
        <AppSidebar
          me={me}
          onSignOut={() => {
            clearToken();
            router.push("/login");
          }}
        />
        <SidebarInset className="min-w-0 bg-background">
          <SiteHeader />
          <div className="@container/main min-w-0 flex-1 p-4 lg:p-6">{children}</div>
          <PreviewFooter />
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  );
}
