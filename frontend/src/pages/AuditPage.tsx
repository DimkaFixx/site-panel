import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth";
import { formatDate } from "../lib";
import type { AuditEntry } from "../types";

export function AuditPage() {
  const { user } = useAuth();
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user?.role !== "admin") {
      setLoading(false);
      return;
    }
    api
      .get<AuditEntry[]>("/api/audit?limit=200")
      .then(setEntries)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Ошибка загрузки"),
      )
      .finally(() => setLoading(false));
  }, [user?.role]);

  if (user?.role !== "admin") {
    return (
      <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
        Доступ только для admin.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Аудит</h1>
        <p className="text-sm text-panel-400">
          Изменения настроек проекта и правки .env
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-panel-400">Загрузка...</div>
      ) : entries.length === 0 ? (
        <div className="text-sm text-panel-400">Пока записей нет.</div>
      ) : (
        <div className="space-y-2">
          {entries.map((entry) => (
            <div
              key={entry.id}
              className="card space-y-2 py-3 text-sm"
            >
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-panel-400">#{entry.id}</span>
                <span className="font-mono text-xs text-accent-300">
                  {entry.action}
                </span>
                <span className="text-panel-300">{entry.username || "—"}</span>
                <span className="font-mono text-xs text-panel-400">
                  {entry.target}
                </span>
                <span className="text-xs text-panel-400">
                  {formatDate(entry.created_at)}
                </span>
                {entry.ip && (
                  <span className="font-mono text-xs text-panel-500">
                    {entry.ip}
                  </span>
                )}
              </div>
              {entry.details && entry.details !== "{}" && (
                <pre className="overflow-auto rounded-lg border border-panel-800 bg-panel-950 p-3 font-mono text-xs text-panel-400">
                  {entry.details}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
