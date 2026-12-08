import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth";
import { ContainerLogs } from "../components/ContainerLogs";
import { CopyButton } from "../components/CopyButton";
import { DeployLog } from "../components/DeployLog";
import { ProjectEnv } from "../components/ProjectEnv";
import { StatusBadge } from "../components/StatusBadge";
import { formatDate, repoDirName } from "../lib";
import type { Deployment, Project, SettingsInfo } from "../types";

interface FormState {
  name: string;
  repo_url: string;
  branch: string;
  db_url: string;
}

function toForm(project: Project): FormState {
  return {
    name: project.name,
    repo_url: project.repo_url,
    branch: project.branch,
    db_url: project.db_url ?? "",
  };
}

export function ProjectDetail() {
  const { id } = useParams();
  const projectId = Number(id);
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [project, setProject] = useState<Project | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [deployments, setDeployments] = useState<Deployment[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [info, setInfo] = useState<SettingsInfo | null>(null);
  const [deployBranch, setDeployBranch] = useState("");
  const [nameEdited, setNameEdited] = useState(false);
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

  const loadInfo = useCallback(async () => {
    const data = await api.get<SettingsInfo>("/api/settings/info");
    setInfo(data);
  }, []);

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
        setNameEdited(false);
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
    loadInfo().catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [projectId, loadDeployments, loadInfo]);

  const handleLogEnd = useCallback(() => {
    refreshProject().catch(() => undefined);
    loadDeployments().catch(() => undefined);
  }, [refreshProject, loadDeployments]);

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
        db_url: form.db_url,
      });
      setProject(data);
      setForm(toForm(data));
      setNotice("Сохранено");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка сохранения");
    } finally {
      setBusy(false);
    }
  };

  const updateRepo = (value: string) => {
    if (!form) return;
    const next: FormState = { ...form, repo_url: value };
    if (!nameEdited && value.trim()) next.name = repoDirName(value);
    setForm(next);
    setBranches([]);
    setDeployBranch("main");
  };

  const fetchBranches = async () => {
    if (!form?.repo_url.trim()) {
      setError("Сначала укажи репозиторий");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const data = await api.post<{ branches: string[] }>(
        `/api/projects/${projectId}/branches`,
        { repo_url: form.repo_url },
      );
      setBranches(data.branches);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка получения веток");
    } finally {
      setBusy(false);
    }
  };

  const deploy = async () => {
    const nextRepo = form?.repo_url.trim() ?? "";
    if (!nextRepo) {
      setError("Сначала укажи репозиторий");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (nextRepo !== project?.repo_url) {
        const saved = await api.patch<Project>(
          `/api/projects/${projectId}`,
          { repo_url: nextRepo, name: form?.name ?? "" },
        );
        setProject(saved);
        setForm(toForm(saved));
        setNotice("Репозиторий сохранён");
      }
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

  const stop = async () => {
    if (
      !window.confirm(
        "Остановить контейнеры проекта? Данные в volumes сохранятся.",
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const dep = await api.post<Deployment>(
        `/api/projects/${projectId}/stop`,
      );
      setActiveDeployId(dep.id);
      await loadDeployments();
      await refreshProject();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка остановки");
    } finally {
      setBusy(false);
    }
  };

  if (!project || !form) {
    return <div className="text-panel-400">Загрузка...</div>;
  }

  const branchOptions = Array.from(
    new Set([project.branch, deployBranch, ...branches].filter(Boolean)),
  );
  const formBranchOptions = Array.from(
    new Set([form.branch, ...branches].filter(Boolean)),
  );
  const upstream = info
    ? `${info.project_caddy_container_name}:${info.project_upstream_port}`
    : "";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{project.name}</h1>
            <StatusBadge status={project.status} />
          </div>
          <div className="mt-1 font-mono text-xs text-panel-400">
            {project.repo_url
              ? `${project.repo_url} @ ${project.branch}`
              : "Репозиторий не задан"}
          </div>
        </div>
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
        <div>
          <label className="label">Репозиторий</label>
          <input
            className="input font-mono"
            value={form.repo_url}
            onChange={(e) => updateRepo(e.target.value)}
            placeholder="https://github.com/user/repo.git"
          />
          <p className="mt-1 text-xs text-panel-400">
            Ссылка на git-репозиторий. Имя подставится из ссылки, ветку выбери
            ниже.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Ветка</label>
            <div className="flex gap-2">
              <select
                className="input"
                value={deployBranch}
                onChange={(e) => setDeployBranch(e.target.value)}
                disabled={!isAdmin}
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
                disabled={busy || !isAdmin}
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
                disabled={!isAdmin}
              />
              Удалить все таблицы БД (public schema)
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="accent-accent-500"
                checked={wipeVolumes}
                onChange={(e) => setWipeVolumes(e.target.checked)}
                disabled={!isAdmin}
              />
              Удалить docker volumes при полной перезаливке
            </label>
            {!isAdmin && (
              <span className="text-xs text-panel-400">
                Ветка и destructive-опции доступны только admin.
              </span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            className="btn-primary"
            onClick={deploy}
            disabled={
              busy ||
              !form.repo_url.trim() ||
              project.status === "deploying" ||
              project.status === "stopping"
            }
          >
            {project.status === "deploying"
              ? "Деплой идёт..."
              : "Запустить деплой"}
          </button>
          <button
            className="btn-secondary"
            onClick={stop}
            disabled={
              busy ||
              project.status === "deploying" ||
              project.status === "stopping"
            }
          >
            {project.status === "stopping" ? "Остановка..." : "Остановить"}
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

      <ContainerLogs projectId={projectId} status={project.status} />

      <div className="card space-y-4">
        <h2 className="font-medium">Настройки проекта</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Название</label>
            <input
              className="input"
              value={form.name}
              onChange={(e) => {
                setForm({ ...form, name: e.target.value });
                setNameEdited(true);
              }}
            />
          </div>
          <div>
            <label className="label">Ветка по умолчанию</label>
            <div className="flex gap-2">
              <select
                className="input font-mono"
                value={form.branch}
                onChange={(e) => setForm({ ...form, branch: e.target.value })}
              >
                {formBranchOptions.map((branch) => (
                  <option key={branch} value={branch}>
                    {branch}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn-secondary whitespace-nowrap"
                onClick={fetchBranches}
                disabled={busy}
              >
                Обновить ветки
              </button>
            </div>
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

      {isAdmin && <ProjectEnv projectId={projectId} />}

      <div className="card space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-medium">Upstream для серверного шлюза</h2>
          <CopyButton text={upstream ? `reverse_proxy ${upstream}` : ""} />
        </div>
        <pre className="overflow-auto rounded-lg border border-panel-700 bg-panel-950 p-4 font-mono text-xs text-panel-300">
          {upstream ? `reverse_proxy ${upstream}` : "Загрузка..."}
        </pre>
        <p className="text-xs text-panel-400">
          Это внутренний Caddy проекта. Его имя и порт 80 заданы в .env панели,
          домен настраивается в Caddyfile серверного шлюза заранее.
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
