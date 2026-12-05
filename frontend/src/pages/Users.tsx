import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAuth } from "../auth";
import { formatDate } from "../lib";
import type { Role, User } from "../types";

export function UsersPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () =>
    api
      .get<User[]>("/api/users")
      .then(setUsers)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Ошибка загрузки"),
      );

  useEffect(() => {
    if (user?.role === "admin") {
      load();
    }
  }, [user?.role]);

  if (user?.role !== "admin") {
    return (
      <div className="card text-panel-400">
        Раздел доступен только администраторам.
      </div>
    );
  }

  const create = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/users", { username, password, role });
      setUsername("");
      setPassword("");
      setRole("member");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка создания");
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (target: User) => {
    setError(null);
    try {
      await api.patch(`/api/users/${target.id}`, {
        is_active: !target.is_active,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка обновления");
    }
  };

  const changeRole = async (target: User, nextRole: Role) => {
    setError(null);
    try {
      await api.patch(`/api/users/${target.id}`, { role: nextRole });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка обновления");
    }
  };

  const remove = async (target: User) => {
    if (!window.confirm(`Удалить пользователя ${target.username}?`)) return;
    setError(null);
    try {
      await api.del(`/api/users/${target.id}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка удаления");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Пользователи</h1>
        <p className="text-sm text-panel-400">
          Участники команды, которым нужен доступ к деплою
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      <form onSubmit={create} className="card space-y-3">
        <h2 className="font-medium">Добавить пользователя</h2>
        <div className="grid gap-3 md:grid-cols-4">
          <div>
            <label className="label">Логин</label>
            <input
              className="input"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="label">Пароль</label>
            <input
              type="password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={8}
              required
            />
          </div>
          <div>
            <label className="label">Роль</label>
            <select
              className="input"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              <option value="member">member</option>
              <option value="admin">admin</option>
            </select>
          </div>
          <div className="flex items-end">
            <button className="btn-primary w-full" disabled={busy}>
              Добавить
            </button>
          </div>
        </div>
      </form>

      <div className="card space-y-2">
        {users.map((item) => (
          <div
            key={item.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-panel-800 bg-panel-850 px-3 py-2 text-sm"
          >
            <div className="flex items-center gap-3">
              <span className="font-medium">{item.username}</span>
              <select
                className="rounded border border-panel-700 bg-panel-800 px-2 py-1 text-xs"
                value={item.role}
                onChange={(e) =>
                  changeRole(item, e.target.value as Role)
                }
              >
                <option value="member">member</option>
                <option value="admin">admin</option>
              </select>
              <span
                className={`badge ${
                  item.is_active
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-red-500/15 text-red-300"
                }`}
              >
                {item.is_active ? "active" : "disabled"}
              </span>
              <span className="text-xs text-panel-400">
                {formatDate(item.created_at)}
              </span>
            </div>
            <div className="flex gap-2">
              <button
                className="btn-ghost"
                onClick={() => toggleActive(item)}
              >
                {item.is_active ? "Отключить" : "Включить"}
              </button>
              <button className="btn-danger" onClick={() => remove(item)}>
                Удалить
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
