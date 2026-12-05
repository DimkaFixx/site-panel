import { useEffect, useState } from "react";
import { api } from "../api/client";
import { CopyButton } from "../components/CopyButton";
import { useAuth } from "../auth";

export function TemplatePage() {
  const { user } = useAuth();
  const [content, setContent] = useState("");
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<{ content: string }>("/api/settings/template")
      .then((data) => {
        setContent(data.content);
        setDraft(data.content);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Ошибка загрузки"),
      );
  }, []);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const data = await api.put<{ content: string }>(
        "/api/settings/template",
        { content: draft },
      );
      setContent(data.content);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка сохранения");
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    if (!window.confirm("Сбросить шаблон к стандартному?")) return;
    setBusy(true);
    setError(null);
    try {
      const data = await api.post<{ content: string }>(
        "/api/settings/template/reset",
      );
      setContent(data.content);
      setDraft(data.content);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка сброса");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Шаблон для агентов</h1>
          <p className="text-sm text-panel-400">
            Скопируй инструкцию в AGENTS.md / CLAUDE.md проекта
          </p>
        </div>
        <div className="flex gap-2">
          <CopyButton text={editing ? draft : content} />
          {user?.role === "admin" && (
            <>
              <button
                className="btn-secondary"
                onClick={reset}
                disabled={busy}
              >
                Сбросить к стандартному
              </button>
              <button
                className="btn-secondary"
                onClick={() => setEditing((value) => !value)}
              >
                {editing ? "Отменить" : "Редактировать"}
              </button>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {editing ? (
        <div className="card space-y-3">
          <textarea
            className="input h-[60vh] font-mono text-xs leading-relaxed"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className="btn-primary" onClick={save} disabled={busy}>
            {busy ? "Сохранение..." : "Сохранить шаблон"}
          </button>
        </div>
      ) : (
        <pre className="overflow-auto rounded-xl border border-panel-700 bg-panel-900 p-6 text-sm leading-relaxed text-panel-300">
          {content}
        </pre>
      )}
    </div>
  );
}
