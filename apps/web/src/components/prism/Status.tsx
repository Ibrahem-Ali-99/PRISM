import { AlertTriangle, Check, CircleDashed, CircleX, Info } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { Tone } from "@/lib/present";

const STYLES: Record<Tone, { className: string; Icon: typeof Check }> = {
  success: { className: "border-success/25 bg-success-soft text-success", Icon: Check },
  warning: { className: "border-warning/25 bg-warning-soft text-warning", Icon: AlertTriangle },
  danger: { className: "border-danger/25 bg-danger-soft text-danger", Icon: CircleX },
  info: { className: "border-brand/20 bg-brand-soft text-brand", Icon: Info },
  neutral: { className: "bg-muted text-muted-foreground", Icon: CircleDashed },
};

/** Status is carried by icon and words as well as colour. */
export function Status({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  const { className, Icon } = STYLES[tone];
  return (
    <Badge variant="outline" className={`rounded-md px-1.5 ${className}`}>
      <Icon aria-hidden="true" />
      {children}
    </Badge>
  );
}

export const severityTone = (severity: string): Tone =>
  severity === "critical" ? "danger" : severity === "high" || severity === "medium" ? "warning" : "neutral";
