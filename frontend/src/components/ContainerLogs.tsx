import { useEffect, useRef, useState } from "react";
import { ApiError, api, apiBase } from "../api/client";

const TAIL = 200;

export function ContainerLogs({
  projectId,
  status,
}: {
  projectId: number;
  status: string;
}) {
  const [services, setServices] = useState<string[]>([]);
  const [service, setService] = useState("");
  const [lines, setLines] = useState<string[]>([]);
  const [running, setRunning] = useState(false);
  const [ended, setEnded] = useState(false);
  const [notDeployed, setNotDeployed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const boxRef = useRef<HTMLPreElement | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    let cancelled = false;
    setNotDeployed(false);
    api
      .get<{ services: string[] }>(`/api/projects/${projectId}/services`)
      .then((data) => {
        if (cancelled) return;
        setServices(data.services);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 409) {
          setServices([]);
          setNotDeployed(true);
        } else {
          setError(
            err instanceof Error ? err.message : "Ошибка загрузки сервисов",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, status]);

  useEffect(() => {
    return () => {
      sourceRef.current?.close();
      sourceRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (boxRef.current) {
      boxRef.current.scrollTop = boxRef.current.scrollHeight;
    }
  }, [lines]);

  const stopStream = () => {
    sourceRef.current?.close();
    sourceRef.current = null;
    setRunning(false);
  };

  const start = () => {
    stopStream();
    setLines([]);
    setEnded(false);
    setError(null);

    const params = new URLSearchParams({ tail: String(TAIL) });
    if (service) params.set("service", service);

    const source = new EventSource(
      `${apiBase()}/api/projects/${projectId}/logs?${params.toString()}`,
      { withCredentials: true },
    );
    sourceRef.current = source;
    setRunning(true);

    source.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type === "log") {
          setLines((prev) => [...prev, payload.line as string]);
        } else if (payload.type === "error") {
          setError(payload.line as string);
        } else if (payload.type === "end") {
          setEnded(true);
          source.close();
          sourceRef.current = null;
          setRunning(false);
        }
      } catch {
        // ignore malformed event
      }
    };

    source.onerror = () => {
      setEnded(true);
      source.close();
      sourceRef.current = null;
      setRunning(false);
    };
  };

  return (
    <div className="card space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-medium">Логи контейнеров</h2>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="input w-auto"
            value={service}
            onChange={(e) => setService(e.target.value)}
            disabled={running || notDeployed}
          >
            <option value="">Все сервисы</option>
            {services.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          {running ? (
            <button className="btn-secondary" onClick={stopStream}>
              Остановить
            </button>
          ) : (
            <button
              className="btn-primary"
              onClick={start}
              disabled={notDeployed}
            >
              Показать логи
            </button>
          )}
        </div>
      </div>

      {notDeployed && (
        <p className="text-sm text-panel-400">
          Контейнеры появятся после первого деплоя.
        </p>
      )}

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-3 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      {!notDeployed && (
        <pre
          ref={boxRef}
          className="h-96 overflow-auto rounded-lg border border-panel-700 bg-panel-950 p-4 font-mono text-xs leading-relaxed text-panel-300"
        >
          {lines.length === 0
            ? running
              ? "Ожидание логов..."
              : "Логи ещё не загружены."
            : lines.join("\n")}
          {ended && "\n\n[поток завершён]"}
        </pre>
      )}
    </div>
  );
}
