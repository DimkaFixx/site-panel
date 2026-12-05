import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Project } from "../types";

export function ProjectNew() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [slug, setSlug] = useState("");
  const [targetDir, setTargetDir] = useState("");
  const [domain, setDomain] = useState("");
  const [upstreamPort, setUpstreamPort] = useState(3000);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const project = await api.post<Project>("/api/projects", {
        name,
        repo_url: repoUrl,
        branch,
        slug: slug || undefined,
        target_dir: targetDir || undefined,
        domain: domain || undefined,
        upstream_port: upstreamPort,
      });
      navigate(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка создания");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Новый проект</h1>
        <p className="text-sm text-panel-400">
          Укажи репозиторий — панель склонирует его в DEPLOY_ROOT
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
            <label className="label">Slug (папка и имя compose-проекта)</label>
            <input
              className="input"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              placeholder="hackathon-app"
            />
          </div>
        </div>

        <div>
          <label className="label">Репозиторий</label>
          <input
            className="input font-mono"
            value={repoUrl}
            onChange={(e) => setRepoUrl(e.target.value)}
            placeholder="git@github.com:org/repo.git"
            required
          />
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="label">Ветка</label>
            <input
              className="input font-mono"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="label">Папка (относительно DEPLOY_ROOT)</label>
            <input
              className="input font-mono"
              value={targetDir}
              onChange={(e) => setTargetDir(e.target.value)}
              placeholder="по умолчанию slug"
            />
          </div>
          <div>
            <label className="label">Порт приложения</label>
            <input
              type="number"
              className="input"
              value={upstreamPort}
              onChange={(e) => setUpstreamPort(Number(e.target.value))}
            />
          </div>
        </div>

        <div>
          <label className="label">Домен (для сниппета Caddy)</label>
          <input
            className="input font-mono"
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            placeholder="app.example.com"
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
