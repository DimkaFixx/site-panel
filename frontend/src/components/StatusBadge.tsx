const STYLES: Record<string, string> = {
  active: "bg-emerald-500/15 text-emerald-300",
  success: "bg-emerald-500/15 text-emerald-300",
  deploying: "bg-amber-500/15 text-amber-300",
  stopping: "bg-amber-500/15 text-amber-300",
  running: "bg-amber-500/15 text-amber-300",
  error: "bg-red-500/15 text-red-300",
  failed: "bg-red-500/15 text-red-300",
  idle: "bg-panel-700 text-panel-300",
  stopped: "bg-panel-700 text-panel-300",
};

export function StatusBadge({ status }: { status: string }) {
  const cls = STYLES[status] ?? STYLES.idle;
  return <span className={`badge ${cls}`}>{status}</span>;
}
