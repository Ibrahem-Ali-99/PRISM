"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  SidebarGroup, SidebarGroupContent, SidebarGroupLabel, SidebarMenu, SidebarMenuButton, SidebarMenuItem, useSidebar,
} from "@/components/ui/sidebar";
import { NAV_GROUPS } from "@/config/navigation";

export const isActive = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

export function NavMain() {
  const pathname = usePathname();
  const { setOpenMobile } = useSidebar();
  return (
    <>
      {NAV_GROUPS.map((group) => (
        <SidebarGroup key={group.label} className="py-1">
          <SidebarGroupLabel className="text-xs text-sidebar-foreground/75">{group.label}</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {group.items.map((item) => (
                <SidebarMenuItem key={item.href}>
                  <SidebarMenuButton asChild tooltip={item.label} isActive={isActive(pathname, item.href)}>
                    <Link href={item.href} onClick={() => setOpenMobile(false)}>
                      <item.icon aria-hidden="true" />
                      <span>{item.label}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      ))}
    </>
  );
}
