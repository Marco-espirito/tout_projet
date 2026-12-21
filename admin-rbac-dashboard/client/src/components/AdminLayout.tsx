import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function AdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    [
      "rounded-lg px-3 py-2 text-sm font-medium transition",
      isActive
        ? "bg-indigo-50 text-indigo-700"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
    ].join(" ");

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Sidebar (visible à partir de md) */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white p-4 md:flex">
        <div className="mb-6 flex items-center gap-2 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
            E
          </span>
          <span className="text-sm font-semibold text-slate-900">
            E-Shop Admin
          </span>
        </div>

        <nav className="flex flex-1 flex-col gap-1">
          <NavLink to="/admin" end className={linkClass}>
            Tableau de bord
          </NavLink>
          <NavLink to="/admin/equipe" className={linkClass}>
            Équipe
          </NavLink>
        </nav>

        <div className="mt-4 border-t border-slate-200 pt-4">
          <div className="px-2 text-sm font-medium text-slate-900">
            {user?.name}
          </div>
          <div className="px-2 text-xs text-slate-400">Administrateur</div>
          <button
            onClick={handleLogout}
            className="mt-3 w-full rounded-lg px-3 py-2 text-left text-sm text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
          >
            Se déconnecter
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        {/* Barre supérieure mobile (la sidebar est cachée < md) */}
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 md:hidden">
          <nav className="flex gap-1">
            <NavLink to="/admin" end className={linkClass}>
              Dashboard
            </NavLink>
            <NavLink to="/admin/equipe" className={linkClass}>
              Équipe
            </NavLink>
          </nav>
          <button
            onClick={handleLogout}
            className="text-sm text-slate-500 hover:text-slate-900"
          >
            Déconnexion
          </button>
        </header>

        <main className="flex-1 p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
