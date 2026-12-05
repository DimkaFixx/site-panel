import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Project } from "../types";

export function ProjectNew() {
  const navigate = useNavigate();
  const [checking, setChecking] = useState(true);
  const [name, setName] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [branches, setBranches] = useState<string[]>([]);
  const [loadingBranches, setLoadingBranches] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .get<Project[]>("/api/projects")
      .then((list) => {
        if (!cancelled && list.length > 0) {
          navigate(`/projects/${list[0].id}`, { replace: true });
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, [navigate]);

  const loadBranches = async () => {
    if (!repoUrl.trim()) {
      setError("Укажи URL репозитория");
      return;
    }
    setLoadingBranches(true);
    setError(null);
    try {
      const data = await api.post<{ branches: string[] }>(
        "/api/projects/branches",
        { repo_url: repoUrl.trim() },
      );
      setBranches(data.branches);
      if (data.branches.length > 0 && !data.branches.includes(branch)) {
        setBranch(data.branches.includes("main") ? "main" : data.branches[0]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Ошибка получения веток",
      );
    } finally {
      setLoadingBranches(false);
    }
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const project = await api.post<Project>("/api/projects", {
        name,
        repo_url: repoUrl,
        branch,
      });
      navigate(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка создания");
    } finally {
      setBusy(false);
    }
  };

  if (checking) {
    return <div className="text-panel-400">Загрузка...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Новый проект</h1>
        <p className="text-sm text-panel-400">
          Репозиторий будет склонирован в DEPLOY_ROOT. Имя внутреннего Caddy
          проекта и порт 80 заданы в .env.
        </p>
      </div>

      <form onSubmit={submit} className="card space-y-4">
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Название</label>
            <input
              className="input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Hackathon App"
              required
            />
          </div>
          <div>
            <label className="label">Ветка</label>
            <div className="flex gap-2">
              <select
                className="input font-mono"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                required
              >
                {branches.length === 0 && (
                  <option value={branch}>{branch}</option>
                )}
                {branches.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn-secondary whitespace-nowrap"
                onClick={loadBranches}
                disabled={loadingBranches || busy}
              >
                {loadingBranches ? "Загрузка..." : "Загрузить ветки"}
              </button>
            </div>
          </div>
        </div>

        <div>
          <label className="label">Репозиторий</label>
          <input
            className="input font-mono"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            onBlur={() => {
              if (repoUrl.trim()) void loadBranches();
            }}
            placeholder="git@github.com:org/repo.git"
            required
          />
        </div>

        {error && (
          <div className="rounded-lg border border-red-900 bg-red-950/40 px-3 py-2 text-sm text-red-300">
            {error}
          </div>
        )}

        <div className="flex gap-3">
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? "Создание..." : "Создать проект"}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => navigate(-1)}
          >
            Отмена
          </button>
        </div>
      </form>
    </div>
  );
}
