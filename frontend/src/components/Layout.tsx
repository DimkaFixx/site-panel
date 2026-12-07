import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

const navLink = ({ isActive }: { isActive: boolean }) =>
  `block rounded-lg px-3 py-2 text-sm transition ${
    isActive
      ? "bg-panel-800 text-white"
      : "text-panel-300 hover:bg-panel-800 hover:text-white"
  }`;

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-64 flex-col border-r border-panel-800 bg-panel-900 p-4">
        <div className="mb-8 px-2">
          <div className="text-lg font-semibold">Site Admin</div>
          <div className="text-xs text-panel-400">deployment panel</div>
        </div>
        <nav className="flex-1 space-y-1">
          <NavLink to="/" end className={navLink}>
            Проект
          </NavLink>
          <NavLink to="/template" className={navLink}>
            Шаблон для агентов
          </NavLink>
          {user?.role === "admin" && (
            <>
              <NavLink to="/audit" className={navLink}>
                Аудит
              </NavLink>
              <NavLink to="/users" className={navLink}>
                Пользователи
              </NavLink>
            </>
          )}
        </nav>
        <div className="border-t border-panel-800 pt-4">
          <div className="mb-2 px-2 text-sm">
            <div className="font-medium">{user?.username}</div>
            <div className="text-xs text-panel-400">{user?.role}</div>
          </div>
          <button onClick={handleLogout} className="btn-secondary w-full">
            Выйти
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-x-hidden p-8">
        <div className="mx-auto max-w-5xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
