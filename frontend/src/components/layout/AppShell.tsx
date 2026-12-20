import { useUiText } from "../../context/LanguageContext";
import { useState } from "react";
import type { ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import Brand from "../common/Brand";
import Icon from "../common/Icon";
import type { IconName } from "../common/Icon";

interface ShellProps {
  children: ReactNode;
  eyebrow: string;
  title: string;
  subtitle?: string;
  action?: ReactNode;
}

type SidebarItem = {
  label: string;
  icon: IconName;
  path?: string;
  adminOnly?: boolean;
  comingSoon?: boolean;
};

// Only Overview and People have working frontend/API routes in this sprint.
const navigation: SidebarItem[] = [
  { label: "Overview", icon: "dashboard", path: "/dashboard" },
  { label: "Documents", icon: "files", comingSoon: true },
  { label: "Approvals", icon: "clock", comingSoon: true },
  { label: "People", icon: "users", path: "/admin/users", adminOnly: true },
];

export default function AppShell({
  children,
  eyebrow,
  title,
  subtitle,
  action,
}: ShellProps) {
  const uiText = useUiText();

  const { user, isAdmin, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const currentSection =
    location.pathname === "/dashboard"
      ? "Overview"
      : location.pathname === "/admin/users"
        ? "People"
        : title;

  const initials = (user?.full_name ?? "U")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

  function signOut() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="df-workspace df-workspace--cloud-blue">
      {menuOpen && (
        <button
          type="button"
          className="df-menu-backdrop"
          aria-label={uiText("Close navigation")}
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside
        className={`df-sidebar df-sidebar--rail ${
          menuOpen ? "df-sidebar--open" : ""
        }`}
      >
        <div className="df-sidebar-top">
          <Brand compact />

          <button
            type="button"
            className="df-sidebar-mobile-close df-icon-button"
            aria-label={uiText("Close navigation")}
            onClick={() => setMenuOpen(false)}
          >
            <Icon name="x" size={18} />
          </button>
        </div>

        <nav className="df-sidebar-nav" aria-label="Workspace navigation">
          {navigation.map(
            ({ label, icon, path, adminOnly, comingSoon }) => {
              const unavailable =
                comingSoon || (adminOnly && !isAdmin);

              if (unavailable || !path) {
                const reason = comingSoon
                  ? "Coming soon"
                  : "Admin access required";

                return (
                  <div
                    key={label}
                    className="df-nav-item df-nav-item--disabled"
                    aria-label={`${label} — ${reason}`}
                    title={`${label} — ${reason}`}
                  >
                    <Icon name={icon} size={20} />
                    <span className="df-rail-label">{label}</span>
                  </div>
                );
              }

              return (
                <NavLink
                  key={label}
                  to={path}
                  end
                  title={label}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) =>
                    `df-nav-item ${
                      isActive ? "df-nav-item--active" : ""
                    }`
                  }
                >
                  <Icon name={icon} size={20} />
                  <span className="df-rail-label">{label}</span>
                </NavLink>
              );
            }
          )}
        </nav>

        <div className="df-sidebar-bottom">
          <button
            className="df-nav-item df-rail-signout"
            type="button"
            title={uiText("Sign out")}
            aria-label={uiText("Sign out")}
            onClick={signOut}
          >
            <Icon name="log-out" size={20} />
            <span className="df-rail-label">{uiText("Sign out")}</span>
          </button>
        </div>
      </aside>

      <div className="df-main-area">
        <header className="df-topbar">
          <div className="df-topbar-left">
            <button
              className="df-mobile-menu df-icon-button"
              type="button"
              aria-label={uiText("Open navigation")}
              onClick={() => setMenuOpen(true)}
            >
              <Icon name="menu" />
            </button>

            <span className="df-breadcrumb">Workspace</span>
            <Icon name="chevron-right" size={14} />
            <strong>{currentSection}</strong>
          </div>

          <div className="df-topbar-right">
            <div className="df-topbar-user">
              <strong>{user?.full_name ?? "Team member"}</strong>
              <small>
                {isAdmin ? uiText("Administrator") : "Team member"}
              </small>
            </div>

            <span
              className="df-topbar-avatar"
              title={user?.email}
            >
              {initials || "U"}
            </span>
          </div>
        </header>

        <main className="df-main-content">
          <div className="df-page-heading">
            <div>
              <div className="df-section-eyebrow">
                {eyebrow}
              </div>

              <h1>{title}</h1>

              {subtitle && <p>{subtitle}</p>}
            </div>

            {action && (
              <div className="df-page-action">
                {action}
              </div>
            )}
          </div>

          {children}

          <footer className="df-main-footer">
            <span>
              © {new Date().getFullYear()} DocFlow AI
            </span>

            <span>A clearer place to work.</span>

            <Link to="/dashboard">{uiText("Overview")}</Link>
          </footer>
        </main>
      </div>
    </div>
  );
}