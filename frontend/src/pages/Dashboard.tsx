import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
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

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Проекты</h1>
          <p className="text-sm text-panel-400">
            Репозитории, которые можно задеплоить на сервер
          </p>
        </div>
        <Link to="/projects/new" className="btn-primary">
          Новый проект
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-panel-400">Загрузка...</div>
      ) : projects.length === 0 ? (
        <div className="card text-center text-panel-400">
          Пока нет проектов. Создай первый.
        </div>
      ) : (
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
                  <div>папка: {project.target_dir}</div>
                  <div>деплой: {formatDate(project.last_deploy_at)}</div>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
