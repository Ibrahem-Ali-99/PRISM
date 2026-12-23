/** One neutral line on every page of the static preview; absent everywhere else. */
export function PreviewFooter() {
  if (process.env.NEXT_PUBLIC_SHOWCASE_MODE !== "1") return null;
  return (
    <footer className="border-t px-4 py-2.5 text-center text-xs text-muted-foreground">
      Interactive preview with sample data. Changes are turned off.
    </footer>
  );
}
