"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import {
  Drawer, DrawerClose, DrawerContent, DrawerDescription, DrawerFooter, DrawerHeader, DrawerTitle, DrawerTrigger,
} from "@/components/ui/drawer";
import { useIsMobile } from "@/hooks/use-mobile";

/** dashboard-01's row viewer: the title opens the record beside the table. */
export function RecordDrawer({
  trigger, title, description, rows, children, action,
}: {
  trigger: React.ReactNode;
  title: string;
  description: string;
  rows: [string, React.ReactNode][];
  children?: React.ReactNode;
  action: { href: string; label: string };
}) {
  const isMobile = useIsMobile();
  return (
    <Drawer direction={isMobile ? "bottom" : "right"}>
      <DrawerTrigger asChild>{trigger}</DrawerTrigger>
      <DrawerContent>
        <DrawerHeader className="gap-1 border-b text-left">
          <DrawerTitle className="break-all">{title}</DrawerTitle>
          <DrawerDescription>{description}</DrawerDescription>
        </DrawerHeader>
        <div className="flex flex-col gap-4 overflow-y-auto p-4 text-sm">
          <dl className="divide-y">
            {rows.map(([name, value]) => (
              <div key={name} className="grid grid-cols-[130px_1fr] gap-3 py-2">
                <dt className="text-muted-foreground">{name}</dt>
                <dd className="min-w-0 break-words font-medium">{value}</dd>
              </div>
            ))}
          </dl>
          {children}
        </div>
        <DrawerFooter className="border-t">
          <Button asChild><Link href={action.href}>{action.label}</Link></Button>
          <DrawerClose asChild><Button variant="outline">Close</Button></DrawerClose>
        </DrawerFooter>
      </DrawerContent>
    </Drawer>
  );
}
