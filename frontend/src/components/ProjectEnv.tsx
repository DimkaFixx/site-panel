import { useEffect, useState } from "react";
import { api } from "../api/client";

interface EnvResponse {
  exists: boolean;
  cloned?: boolean;
  content?: string;
  path: string;
}

export function ProjectEnv({ projectId }: { projectId: number }) {
  const [loaded, setLoaded] = useState(false);
  const [exists, setExists] = useState(false);
  const [cloned, setCloned] = useState(true);
  const [creating, setCreating] = useState(false);
  const [path, setPath] = useState("");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .get<EnvResponse>(`/api/projects/${projectId}/env`)
      .then((data) => {
        if (cancelled) return;
        setExists(data.exists);
        setCloned(data.cloned ?? true);
        setPath(data.path);
        setDraft(data.content ?? "");
        setLoaded(true);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Ошибка загрузки .env");
        setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const save = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const data = await api.put<EnvResponse>(`/api/projects/${projectId}/env`, {
        content: draft,
      });
      setExists(true);
      setCreating(false);
      setPath(data.path);
      setNotice(
        "Сохранено. Изменения применятся при следующем деплое или перезапуске.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка сохранения");
    } finally {
      setBusy(false);
    }
  };

  const showEditor = cloned && (exists || creating);

  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-medium">Переменные окружения (.env)</h2>
      </div>

      <p className="text-xs text-panel-400">
        Файл должен лежать в корне проекта рядом с{" "}
        <code className="font-mono">docker-compose.prod.yml</code>.
        {path && (
          <>
            {" "}
            Текущий путь: <code className="font-mono">{path}</code>
          </>
        )}
      </p>

      <p className="rounded-lg border border-amber-900 bg-amber-950/40 px-3 py-2 text-xs text-amber-300">
        В .env обычно лежат секреты. Не публикуй их и не храни в git.
      </p>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-3 py-2 text-sm text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-900 bg-emerald-950/40 px-3 py-2 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      {!loaded ? (
        <div className="text-sm text-panel-400">Загрузка...</div>
      ) : !cloned ? (
        <p className="text-sm text-panel-300">
          Сначала задеплой проект — после клонирования здесь появится{" "}
          <code className="font-mono">.env</code>.
        </p>
      ) : !showEditor ? (
        <div className="space-y-3">
          <p className="text-sm text-panel-300">
            Файл <code className="font-mono">.env</code> не найден.
          </p>
          <button
            className="btn-secondary"
            onClick={() => {
              setCreating(true);
              setDraft("");
              setError(null);
              setNotice(null);
            }}
          >
            Создать .env
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {!exists && (
            <p className="text-xs text-panel-400">
              Файла ещё нет — он будет создан при сохранении.
            </p>
          )}
          <textarea
            className="input h-[50vh] font-mono text-xs leading-relaxed"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            spellCheck={false}
            placeholder="KEY=value"
          />
          <div className="flex gap-3">
            <button className="btn-primary" onClick={save} disabled={busy}>
              {busy ? "Сохранение..." : "Сохранить .env"}
            </button>
            {!exists && (
              <button
                className="btn-secondary"
                onClick={() => {
                  setCreating(false);
                  setDraft("");
                }}
                disabled={busy}
              >
                Отмена
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
