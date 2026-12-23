"use client";

import { useEffect, useState } from "react";
import { EmptyNote } from "@/components/prism/Panel";
import { Heading } from "@/components/workspace/layout";
import { Block, Facts, Notice } from "@/components/workspace/parts";
import { api, ReconciliationWorkspace } from "@/lib/api";
import { humanize } from "@/lib/present";
import { isShowcaseClient } from "@/showcase/config";

type Policy = ReconciliationWorkspace["tolerance_policy"];

/** The policy is only served as part of a reconciliation view, so take it from the first one that loads. */
async function findPolicy(): Promise<Policy | null> {
  const { items } = await api.documents();
  for (const doc of items.filter((item) => item.status === "ready").slice(0, 25)) {
    const policy = await api.reconciliationWorkspace(doc.id).then((value) => value.tolerance_policy, () => null);
    if (policy) return policy;
  }
  return null;
}

export default function SettingsPage() {
  const [me, setMe] = useState<Awaited<ReturnType<typeof api.me>> | null>(null);
  const [policy, setPolicy] = useState<Policy | null | undefined>(undefined);
  const demo = isShowcaseClient();

  useEffect(() => {
    api.me().then(setMe).catch(() => undefined);
    findPolicy().then(setPolicy).catch(() => setPolicy(null));
  }, []);

  return (
    <div className="space-y-4">
      <Heading title="Settings" description="The account and rules this workspace is running with." />
      <Notice>Nothing on this page can be changed from the web interface.</Notice>
      <div className="grid items-start gap-4 @[900px]/main:grid-cols-2">
        <Block title="Account">
          <div className="px-4 py-1">
            <Facts rows={[["Name", me?.full_name ?? "—"], ["Email", me?.email ?? "—"], ["Role", me ? humanize(me.role) : "—"]]} />
          </div>
        </Block>
        <Block title="Session">
          <div className="px-4 py-1">
            <Facts
              rows={[
                ["Mode", demo ? "Recorded demo" : "Live API"],
                ["Changes", demo ? "Disabled: there is nothing to write to" : "Permitted according to your role"],
                ["Data", demo ? "Synthetic records captured before the reconciliation fixes" : "Your tenant"],
              ]}
            />
          </div>
        </Block>
        <Block title="Reconciliation tolerance" note={policy ? `Policy version ${policy.version}` : undefined}>
          {policy === undefined ? <EmptyNote>Loading policy…</EmptyNote> : null}
          {policy === null ? <EmptyNote>No policy is visible until a document has been reconciled.</EmptyNote> : null}
          {policy ? (
            <div className="px-4 py-1">
              <Facts rows={Object.entries(policy.config).map(([key, value]) => [humanize(key.replace("_pct_", "_percent_").replace("_abs_", "_absolute_")), String(value)])} />
            </div>
          ) : null}
        </Block>
      </div>
    </div>
  );
}
