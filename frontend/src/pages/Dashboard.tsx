import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { api } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { formatDate } from "../lib";
import type { Project } from "../types";

export function Dashboard() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Project[]>("/api/projects")
      .then(setProjects)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Ошибка загрузки"),
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="text-panel-400">Загрузка...</div>;
  }

  if (error) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-semibold">Проект</h1>
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      </div>
    );
  }

  if (projects.length === 1) {
    return <Navigate to={`/projects/${projects[0].id}`} replace />;
  }

  if (projects.length === 0) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold">Проект</h1>
          <p className="text-sm text-panel-400">
            Панель рассчитана на один проект
          </p>
        </div>
        <div className="card space-y-4 text-center">
          <p className="text-panel-300">Проект ещё не настроен.</p>
          <p className="text-sm text-panel-400">
            Укажи <code className="font-mono">PROJECT_REPO_URL</code> в{" "}
            <code className="font-mono">.env</code> и перезапусти панель.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Проект</h1>
        <p className="text-sm text-panel-400">
          Панель рассчитана на один проект
        </p>
      </div>

      <div className="rounded-lg border border-amber-900 bg-amber-950/40 px-4 py-3 text-sm text-amber-300">
        Найдено несколько проектов ({projects.length}). Оставь один — удали
        лишние, иначе панель не перейдёт в режим одного проекта.
      </div>

      <div className="space-y-3">
        {projects.map((project) => (
          <Link
            key={project.id}
            to={`/projects/${project.id}`}
            className="card block transition hover:border-panel-600"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-3">
                  <span className="truncate font-medium">{project.name}</span>
                  <StatusBadge status={project.status} />
                </div>
                <div className="mt-1 truncate font-mono text-xs text-panel-400">
                  {project.repo_url} @ {project.branch}
                </div>
              </div>
              <div className="text-right text-xs text-panel-400">
                <div>деплой: {formatDate(project.last_deploy_at)}</div>
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
