import { EmptyState } from "@/components/EmptyState";
import { PageHeader } from "@/components/PageHeader";

export function ModulePlaceholder({ title }: { title: string }) {
  return (
    <div>
      <PageHeader title={title} subtitle="Phase 1B shell only — functionality scheduled for a later phase." />
      <EmptyState
        title="Intentional empty state"
        description="This screen validates navigation and design consistency. No fabricated operational data is shown here."
      />
    </div>
  );
}