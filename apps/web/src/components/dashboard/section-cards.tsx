"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardAction, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "cn";

export type Stat = {
  label: string;
  value: number | undefined;
  badge?: { text: string; className?: string };
  headline: string;
  detail: string;
  href: string;
};

/** dashboard-01 section cards, carrying record counts in place of the sample trends. */
export function SectionCards({ stats }: { stats: Stat[] }) {
  return (
    <div className="grid grid-cols-1 gap-4 @xl/main:grid-cols-2 @5xl/main:grid-cols-4">
      {stats.map((stat) => (
        <Card key={stat.label} data-stat={stat.label} className="@container/card gap-3 bg-linear-to-t from-primary/5 to-card py-5 shadow-xs">
          <CardHeader className="px-5">
            <CardDescription>
              <Link href={stat.href} className="inline-flex items-center gap-1 whitespace-nowrap font-medium hover:text-foreground hover:underline">
                {stat.label}
                <ArrowUpRight className="size-3.5" aria-hidden="true" />
              </Link>
            </CardDescription>
            <CardTitle className="text-3xl font-semibold tabular-nums @[280px]/card:text-4xl">
              {stat.value ?? <Skeleton className="h-9 w-14" />}
            </CardTitle>
            {stat.badge ? (
              <CardAction>
                <Badge variant="outline" className={cn("h-auto shrink whitespace-normal text-right", stat.badge.className)}>{stat.badge.text}</Badge>
              </CardAction>
            ) : null}
          </CardHeader>
          <CardFooter className="flex-col items-start gap-1 px-5 text-sm">
            <p className="font-medium">{stat.headline}</p>
            <p className="text-muted-foreground">{stat.detail}</p>
          </CardFooter>
        </Card>
      ))}
    </div>
  );
}
