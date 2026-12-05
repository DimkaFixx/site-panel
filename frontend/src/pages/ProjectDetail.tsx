import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { CopyButton } from "../components/CopyButton";
import { DeployLog } from "../components/DeployLog";
import { StatusBadge } from "../components/StatusBadge";
import { formatDate } from "../lib";
import type { Deployment, Project } from "../types";

interface FormState {
  name: string;
  repo_url: string;
  branch: string;
  target_dir: string;
  domain: string;
  upstream_port: number;
  upstream_service: string;
  db_url: string;
}

function toForm(project: Project): FormState {
  return {
    name: project.name,
    repo_url: project.repo_url,
    branch: project.branch,
    target_dir: project.target_dir,
    domain: project.domain ?? "",
    upstream_port: project.upstream_port,
    upstream_service: project.upstream_service ?? "",
    db_url: project.db_url ?? "",
  };
}

export function ProjectDetail() {
  const { id } = useParams();
  const projectId = Number(id);
  const navigate = useNavigate();

  const [project, setProject] = useState<Project | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [deployments, setDeployments] = useState<Deployment[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [snippet, setSnippet] = useState("");
  const [deployBranch, setDeployBranch] = useState("");
  const [resetDb, setResetDb] = useState(false);
  const [wipeVolumes, setWipeVolumes] = useState(false);
  const [activeDeployId, setActiveDeployId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadDeployments = useCallback(async () => {
    const list = await api.get<Deployment[]>(
      `/api/projects/${projectId}/deployments`,
    );
    setDeployments(list);
    return list;
  }, [projectId]);

  const loadSnippet = useCallback(async () => {
    const data = await api.get<{ snippet: string }>(
      `/api/projects/${projectId}/caddy`,
    );
    setSnippet(data.snippet);
  }, [projectId]);

  const refreshProject = useCallback(async () => {
    const data = await api.get<Project>(`/api/projects/${projectId}`);
    setProject(data);
    setDeployBranch((current) => current || data.branch);
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    api
      .get<Project>(`/api/projects/${projectId}`)
      .then((data) => {
        if (cancelled) return;
        setProject(data);
        setForm(toForm(data));
        setDeployBranch(data.branch);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Ошибка загрузки"),
      );
    loadDeployments()
      .then((list) => {
        const running = list.find((item) => item.status === "running");
        if (running && !cancelled) {
          setActiveDeployId(running.id);
        }
      })
      .catch(() => undefined);
    loadSnippet().catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [projectId, loadDeployments, loadSnippet]);

  const handleLogEnd = useCallback(() => {
    refreshProject().catch(() => undefined);
    loadDeployments().catch(() => undefined);
    loadSnippet().catch(() => undefined);
  }, [refreshProject, loadDeployments, loadSnippet]);

  const save = async () => {
    if (!form) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const data = await api.patch<Project>(`/api/projects/${projectId}`, {
        name: form.name,
        repo_url: form.repo_url,
        branch: form.branch,
        target_dir: form.target_dir,
        domain: form.domain,
        upstream_port: form.upstream_port,
        upstream_service: form.upstream_service,
        db_url: form.db_url,
      });
      setProject(data);
      setForm(toForm(data));
      setNotice("Сохранено");
      await loadSnippet();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка сохранения");
    } finally {
      setBusy(false);
    }
  };

  const fetchBranches = async () => {
    setBusy(true);
    setError(null);
    try {
      const data = await api.post<{ branches: string[] }>(
        `/api/projects/${projectId}/branches`,
      );
      setBranches(data.branches);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка получения веток");
    } finally {
      setBusy(false);
    }
  };

  const deploy = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const dep = await api.post<Deployment>(
        `/api/projects/${projectId}/deploy`,
        {
          branch: deployBranch,
          reset_db: resetDb,
          wipe_volumes: wipeVolumes,
        },
      );
      setActiveDeployId(dep.id);
      await loadDeployments();
      await refreshProject();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка деплоя");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm("Удалить проект? Контейнеры будут остановлены.")) return;
    setBusy(true);
    try {
      await api.del(`/api/projects/${projectId}`);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка удаления");
      setBusy(false);
    }
  };

  if (!project || !form) {
    return <div className="text-panel-400">Загрузка...</div>;
  }

  const branchOptions = Array.from(
    new Set([project.branch, deployBranch, ...branches].filter(Boolean)),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{project.name}</h1>
            <StatusBadge status={project.status} />
          </div>
          <div className="mt-1 font-mono text-xs text-panel-400">
            {project.repo_url} @ {project.branch} · slug: {project.slug}
          </div>
        </div>
        <button className="btn-danger" onClick={remove} disabled={busy}>
          Удалить проект
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-900 bg-emerald-950/40 px-4 py-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      <div className="card space-y-4">
        <h2 className="font-medium">Деплой</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Ветка</label>
            <div className="flex gap-2">
              <select
                className="input"
                value={deployBranch}
                onChange={(e) => setDeployBranch(e.target.value)}
              >
                {branchOptions.map((branch) => (
                  <option key={branch} value={branch}>
                    {branch}
                  </option>
                ))}
              </select>
              <button
                className="btn-secondary whitespace-nowrap"
                onClick={fetchBranches}
                disabled={busy}
              >
                Обновить ветки
              </button>
            </div>
          </div>
          <div className="flex flex-col justify-end gap-2 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="accent-accent-500"
                checked={resetDb}
                onChange={(e) => setResetDb(e.target.checked)}
              />
              Удалить все таблицы БД (public schema)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="accent-accent-500"
                checked={wipeVolumes}
                onChange={(e) => setWipeVolumes(e.target.checked)}
              />
              Удалить docker volumes при полной перезаливке
            </label>
          </div>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            className="btn-primary"
            onClick={deploy}
            disabled={busy || project.status === "deploying"}
          >
            {project.status === "deploying" ? "Деплой идёт..." : "Запустить деплой"}
          </button>
          <span className="text-xs text-panel-400">
            Обновление: git fetch + reset. При смене репозитория — полная
            перезаливка.
          </span>
        </div>
      </div>

      {activeDeployId !== null && (
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">Логи деплоя #{activeDeployId}</h2>
            <button
              className="btn-ghost"
              onClick={() => setActiveDeployId(null)}
            >
              Закрыть
            </button>
          </div>
          <DeployLog
            deploymentId={activeDeployId}
            onEnd={handleLogEnd}
          />
        </div>
      )}

      <div className="card space-y-4">
        <h2 className="font-medium">Настройки проекта</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Название</label>
            <input
              className="input"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Репозиторий</label>
            <input
              className="input font-mono"
              value={form.repo_url}
              onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Ветка по умолчанию</label>
            <input
              className="input font-mono"
              value={form.branch}
              onChange={(e) => setForm({ ...form, branch: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Папка (относительно DEPLOY_ROOT)</label>
            <input
              className="input font-mono"
              value={form.target_dir}
              onChange={(e) => setForm({ ...form, target_dir: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Домен</label>
            <input
              className="input font-mono"
              value={form.domain}
              onChange={(e) => setForm({ ...form, domain: e.target.value })}
              placeholder="app.example.com"
            />
          </div>
          <div>
            <label className="label">Порт приложения (внутри)</label>
            <input
              type="number"
              className="input"
              value={form.upstream_port}
              onChange={(e) =>
                setForm({ ...form, upstream_port: Number(e.target.value) })
              }
            />
          </div>
          <div>
            <label className="label">Сервис для Caddy (опционально)</label>
            <input
              className="input font-mono"
              value={form.upstream_service}
              onChange={(e) =>
                setForm({ ...form, upstream_service: e.target.value })
              }
              placeholder="app"
            />
          </div>
          <div>
            <label className="label">DATABASE_URL проекта (опционально)</label>
            <input
              className="input font-mono"
              value={form.db_url}
              onChange={(e) => setForm({ ...form, db_url: e.target.value })}
              placeholder="по умолчанию из .env панели"
            />
          </div>
        </div>
        <button className="btn-primary" onClick={save} disabled={busy}>
          Сохранить
        </button>
      </div>

      <div className="card space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-medium">Сниппет для серверного Caddy</h2>
          <CopyButton text={snippet} />
        </div>
        <pre className="overflow-auto rounded-lg border border-panel-700 bg-panel-950 p-4 font-mono text-xs text-panel-300">
          {snippet}
        </pre>
        <p className="text-xs text-panel-400">
          Upstream: {project.upstream_container ?? "—"}:{project.upstream_port}
        </p>
      </div>

      <div className="card space-y-3">
        <h2 className="font-medium">История деплоев</h2>
        {deployments.length === 0 ? (
          <div className="text-sm text-panel-400">Пока деплоев не было.</div>
        ) : (
          <div className="space-y-2">
            {deployments.map((dep) => (
              <div
                key={dep.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-panel-800 bg-panel-850 px-3 py-2 text-sm"
              >
                <div className="flex items-center gap-3">
                  <span className="text-panel-400">#{dep.id}</span>
                  <StatusBadge status={dep.status} />
                  <span className="font-mono text-xs text-panel-400">
                    {dep.action} · {dep.branch}
                    {dep.commit_sha ? ` · ${dep.commit_sha.slice(0, 7)}` : ""}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-panel-400">
                    {formatDate(dep.started_at)}
                  </span>
                  <button
                    className="btn-ghost"
                    onClick={() => setActiveDeployId(dep.id)}
                  >
                    Логи
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
