"use client";

import Link from "next/link";
import { Logo, LogoMark } from "@/components/brand/Logo";
import { NavMain } from "@/components/dashboard/nav-main";
import { Me, NavUser } from "@/components/dashboard/nav-user";
import { Sidebar, SidebarContent, SidebarFooter, SidebarHeader, SidebarRail } from "@/components/ui/sidebar";

export function AppSidebar({ me, onSignOut }: { me: Me | null; onSignOut: () => void }) {
  return (
    <Sidebar variant="inset" collapsible="icon">
      <SidebarHeader className="px-3 py-3 group-data-[collapsible=icon]:px-2">
        <Link href="/portfolio" aria-label="PRISM product page" className="flex h-8 items-center">
          <span className="group-data-[collapsible=icon]:hidden"><Logo tone="light" /></span>
          <span className="hidden group-data-[collapsible=icon]:block"><LogoMark className="size-8" /></span>
        </Link>
      </SidebarHeader>
      <SidebarContent>
        <NavMain />
      </SidebarContent>
      <SidebarFooter>
        <NavUser me={me} onSignOut={onSignOut} />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
