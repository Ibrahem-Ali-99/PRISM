export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="prism-card p-8 text-center">
      <h2 className="text-[16px] font-medium">{title}</h2>
      <p className="mt-2 text-[13px] text-[color:var(--text-muted)] max-w-xl mx-auto">{description}</p>
    </div>
  );
}