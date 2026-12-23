"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { isActive } from "@/components/dashboard/nav-main";
import {
  Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { MAIN_NAV } from "@/config/navigation";
import { SHOWCASE_MODE } from "@/showcase/config";
import { ShowcaseBanner } from "@/showcase/ShowcaseBanner";

export function SiteHeader() {
  const pathname = usePathname();
  const section = MAIN_NAV.find((item) => isActive(pathname, item.href));
  const onDetail = section ? pathname.replace(/\/$/, "") !== section.href : false;
  return (
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2 rounded-t-xl border-b bg-card/95 px-3 backdrop-blur lg:px-6">
      <SidebarTrigger className="-ml-1" />
      <Separator orientation="vertical" className="mr-1 data-[orientation=vertical]:h-4" />
      <Breadcrumb className="min-w-0">
        <BreadcrumbList className="flex-nowrap">
          <BreadcrumbItem className={onDetail ? "hidden sm:inline-flex" : ""}>
            {onDetail && section ? (
              <BreadcrumbLink asChild><Link href={section.href}>{section.label}</Link></BreadcrumbLink>
            ) : (
              <BreadcrumbPage className="truncate font-medium">{section?.label ?? "Workspace"}</BreadcrumbPage>
            )}
          </BreadcrumbItem>
          {onDetail ? (
            <>
              <BreadcrumbSeparator className="hidden sm:block" />
              <BreadcrumbItem><BreadcrumbPage className="font-medium">Document</BreadcrumbPage></BreadcrumbItem>
            </>
          ) : null}
        </BreadcrumbList>
      </Breadcrumb>
      <div className="ml-auto">{SHOWCASE_MODE ? <ShowcaseBanner /> : null}</div>
    </header>
  );
}
