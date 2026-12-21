import { AppShell } from "@/components/AppShell";
import { ShowcaseBanner } from "@/showcase/ShowcaseBanner";
import { SHOWCASE_MODE } from "@/showcase/config";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell>
      {SHOWCASE_MODE ? <ShowcaseBanner /> : null}
      {children}
    </AppShell>
  );
}