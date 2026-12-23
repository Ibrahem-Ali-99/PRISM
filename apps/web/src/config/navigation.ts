import {
  Activity, ArrowLeftRight, BarChart3, Building2, ClipboardCheck, FileSearch, FileText, FlaskConical,
  LayoutDashboard, Plug, Settings, TriangleAlert, type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };
export type NavGroup = { label: string; items: NavItem[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Process",
    items: [
      { href: "/overview", label: "Overview", icon: LayoutDashboard },
      { href: "/documents", label: "Documents", icon: FileText },
      { href: "/extraction-review", label: "Extraction review", icon: FileSearch },
      { href: "/reconciliation", label: "Reconciliation", icon: ArrowLeftRight },
      { href: "/exceptions", label: "Exceptions", icon: TriangleAlert },
      { href: "/approvals", label: "Approvals", icon: ClipboardCheck },
    ],
  },
  {
    label: "Records and systems",
    items: [
      { href: "/suppliers", label: "Suppliers and products", icon: Building2 },
      { href: "/integrations", label: "Integrations", icon: Plug },
    ],
  },
  {
    label: "Insight",
    items: [
      { href: "/analytics", label: "Analytics", icon: BarChart3 },
      { href: "/evaluation-lab", label: "Evaluation Lab", icon: FlaskConical },
      { href: "/audit-logs", label: "Audit log", icon: Activity },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export const MAIN_NAV: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);
