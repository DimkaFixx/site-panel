export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("ru-RU");
}

export function repoDirName(url: string): string {
  let value = (url || "").trim().replace(/\/+$/, "");
  if (value.endsWith(".git")) value = value.slice(0, -4);
  const last = value ? (value.split(/[/\\:]/).pop() ?? "") : "";
  const name = last
    .replace(/[^A-Za-z0-9._-]+/g, "-")
    .replace(/^[._-]+|[._-]+$/g, "");
  return name.slice(0, 64) || "project";
}
