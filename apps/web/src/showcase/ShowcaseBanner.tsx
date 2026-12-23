"use client";

import { Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

/** Always visible in the header, with the full disclosure in a dialog. */
export function ShowcaseBanner() {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" className="border-warning/30 bg-warning-soft text-warning hover:bg-warning-soft hover:text-warning">
          <Lock aria-hidden="true" />
          <span>Recorded demo<span className="hidden md:inline">, read-only</span></span>
          <span className="hidden font-normal xl:inline">· synthetic data captured before the reconciliation fixes</span>
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Recorded demonstration, read-only</DialogTitle>
          <DialogDescription>What you are looking at, and what not to conclude from it.</DialogDescription>
        </DialogHeader>
        <p className="text-sm leading-relaxed">
          Metrics and documents are frozen fixtures of synthetic data. There are no uploads and no ERP writes; every
          control that writes is disabled.
        </p>
        <p className="text-sm leading-relaxed">
          Document and reconciliation records were captured before the reconciliation fixes. A recorded “passed” or
          “ready” status, or an invoiced quantity of 0, may be a result of those defects. Do not read them as current
          behaviour.
        </p>
      </DialogContent>
    </Dialog>
  );
}
