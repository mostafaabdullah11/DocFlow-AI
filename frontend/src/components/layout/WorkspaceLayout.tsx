import { useUiText } from "../../context/LanguageContext";
import type {
  ReactNode,
} from "react";

import {
  Link,
  useNavigate,
} from "react-router-dom";

import {
  useAuth,
} from "../../context/AuthContext";

interface WorkspaceLayoutProps {
  activeItem: "dashboard" | "team";
  title: string;
  subtitle: string;
  action?: ReactNode;
  children: ReactNode;
}

const workspaceLayoutStyles = `
  .df-workspace,
  .df-workspace * {
    box-sizing: border-box;
  }

  .df-workspace {
    min-height: 100vh;
    min-height: 100svh;
    display: grid;
    grid-template-columns: 248px minmax(0, 1fr);
    background: #f3f4f6;
    color: #161c2d;
    font-family: Inter, Arial, sans-serif;
  }

  .df-workspace-sidebar {
    background: #ffffff;
    border-right: 1px solid #e8eaee;
    padding: 22px 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .df-workspace-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 10px 10px;
  }

  .df-workspace-brand-mark {
    width: 38px;
    height: 38px;
    border-radius: 12px;
    background: linear-gradient(135deg, #19b36b, #0d9f5e);
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 900;
    font-size: 16px;
    box-shadow: 0 12px 26px rgba(25, 179, 107, 0.18);
  }

  .df-workspace-brand-name {
    font-size: 22px;
    font-weight: 800;
    letter-spacing: -0.6px;
    color: #0f1727;
  }

  .df-workspace-brand-name span {
    color: #19b36b;
  }

  .df-workspace-nav {
    display: grid;
    gap: 8px;
  }

  .df-workspace-nav-link {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 48px;
    padding: 0 14px;
    border-radius: 16px;
    text-decoration: none;
    color: #4f5b6d;
    font-size: 14px;
    font-weight: 700;
    transition: 0.2s ease;
  }

  .df-workspace-nav-link:hover {
    background: #f4f6f8;
    color: #111827;
  }

  .df-workspace-nav-link-active {
    background: #f0f3f5;
    color: #111827;
  }

  .df-workspace-nav-icon {
    width: 26px;
    height: 26px;
    border-radius: 10px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
    background: #f6f7f9;
    color: #1f2937;
  }

  .df-workspace-nav-link-active .df-workspace-nav-icon {
    background: #e8faf0;
    color: #19b36b;
  }

  .df-workspace-sidebar-bottom {
    margin-top: auto;
    padding-top: 14px;
    border-top: 1px solid #eef1f4;
  }

  .df-workspace-profile {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 8px 14px;
  }

  .df-workspace-avatar {
    width: 42px;
    height: 42px;
    flex-shrink: 0;
    border-radius: 14px;
    background: linear-gradient(135deg, #dff7ea, #ecfaf3);
    color: #0e8f55;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: 900;
  }

  .df-workspace-profile-info {
    min-width: 0;
  }

  .df-workspace-profile-name {
    font-size: 13px;
    font-weight: 800;
    color: #161c2d;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .df-workspace-profile-role {
    margin-top: 4px;
    font-size: 11px;
    color: #7a8597;
  }

  .df-workspace-logout {
    width: 100%;
    min-height: 44px;
    border: 1px solid #e5e9ef;
    border-radius: 14px;
    background: #ffffff;
    color: #253041;
    font-family: inherit;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    transition: 0.2s ease;
  }

  .df-workspace-logout:hover {
    background: #f7f8fa;
  }

  .df-workspace-main {
    min-width: 0;
    padding: 22px;
  }

  .df-workspace-surface {
    min-height: calc(100vh - 44px);
    min-height: calc(100svh - 44px);
    background: #ffffff;
    border: 1px solid #e8eaee;
    border-radius: 28px;
    overflow: hidden;
    box-shadow: 0 24px 60px rgba(19, 30, 46, 0.05);
  }

  .df-workspace-topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 18px 22px;
    border-bottom: 1px solid #edf0f3;
    background: #ffffff;
  }

  .df-workspace-search {
    flex: 1;
    min-width: 220px;
    max-width: 520px;
  }

  .df-workspace-search input {
    width: 100%;
    height: 46px;
    border: 1px solid #e6eaee;
    border-radius: 999px;
    outline: none;
    background: #fafbfc;
    padding: 0 18px;
    color: #1f2937;
    font-family: inherit;
    font-size: 13px;
  }

  .df-workspace-search input:focus {
    border-color: #19b36b;
    background: #ffffff;
    box-shadow: 0 0 0 4px rgba(25, 179, 107, 0.08);
  }

  .df-workspace-topbar-right {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }

  .df-workspace-user-pill {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px 6px 6px;
    border-radius: 999px;
    background: #f7f9fb;
    border: 1px solid #e8edf1;
  }

  .df-workspace-user-pill-avatar {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: #e8faf0;
    color: #0d9f5e;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    font-weight: 900;
  }

  .df-workspace-user-pill-text {
    font-size: 12px;
    font-weight: 800;
    color: #1f2937;
  }

  .df-workspace-content {
    padding: 26px 22px 24px;
  }

  .df-workspace-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 18px;
    flex-wrap: wrap;
    margin-bottom: 24px;
  }

  .df-workspace-title {
    margin: 0;
    font-size: clamp(28px, 3vw, 42px);
    line-height: 1.08;
    letter-spacing: -1.2px;
    color: #101827;
    font-weight: 800;
  }

  .df-workspace-subtitle {
    margin: 10px 0 0;
    color: #778396;
    font-size: 14px;
    line-height: 1.8;
    max-width: 620px;
  }

  .df-workspace-action-slot {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  @media (max-width: 1080px) {
    .df-workspace {
      grid-template-columns: 1fr;
    }

    .df-workspace-sidebar {
      border-right: none;
      border-bottom: 1px solid #e8eaee;
    }

    .df-workspace-main {
      padding: 14px;
    }

    .df-workspace-surface {
      min-height: auto;
    }
  }

  @media (max-width: 640px) {
    .df-workspace-topbar,
    .df-workspace-content {
      padding-left: 16px;
      padding-right: 16px;
    }

    .df-workspace-header {
      margin-bottom: 18px;
    }

    .df-workspace-search {
      max-width: 100%;
      width: 100%;
    }

    .df-workspace-topbar {
      align-items: stretch;
      flex-direction: column;
    }

    .df-workspace-topbar-right {
      justify-content: space-between;
    }
  }
`;

export default function WorkspaceLayout({
  activeItem,
  title,
  subtitle,
  action,
  children,
}: WorkspaceLayoutProps) {
  const uiText = useUiText();

  const {
    user,
    isAdmin,
    logout,
  } = useAuth();

  const navigate = useNavigate();

  if (!user) {
    return null;
  }

  const initials = user.full_name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

  function handleLogout(): void {
    logout();

    navigate("/login", {
      replace: true,
    });
  }

  return (
    <>
      <style>{workspaceLayoutStyles}</style>

      <div className="df-workspace">
        <aside className="df-workspace-sidebar">
          <div className="df-workspace-brand">
            <div className="df-workspace-brand-mark">
              D
            </div>

            <div className="df-workspace-brand-name">
              DocFlow <span>AI</span>
            </div>
          </div>

          <nav
            className="df-workspace-nav"
            aria-label="Workspace navigation"
          >
            <Link
              to="/dashboard"
              className={
                "df-workspace-nav-link" +
                (
                  activeItem === "dashboard"
                    ? " df-workspace-nav-link-active"
                    : ""
                )
              }
            >
              <span className="df-workspace-nav-icon">
                ⌂
              </span>{uiText("Dashboard")}</Link>

            {isAdmin && (
              <Link
                to="/admin/users"
                className={
                  "df-workspace-nav-link" +
                  (
                    activeItem === "team"
                      ? " df-workspace-nav-link-active"
                      : ""
                  )
                }
              >
                <span className="df-workspace-nav-icon">
                  ☰
                </span>{uiText("Team Management")}</Link>
            )}
          </nav>

          <div className="df-workspace-sidebar-bottom">
            <div className="df-workspace-profile">
              <div className="df-workspace-avatar">
                {initials}
              </div>

              <div className="df-workspace-profile-info">
                <div className="df-workspace-profile-name">
                  {user.full_name}
                </div>

                <div className="df-workspace-profile-role">
                  {isAdmin
                    ? uiText("Company Administrator")
                    : uiText("Employee")}
                </div>
              </div>
            </div>

            <button
              type="button"
              className="df-workspace-logout"
              onClick={handleLogout}
            >{uiText("Sign Out")}</button>
          </div>
        </aside>

        <main className="df-workspace-main">
          <div className="df-workspace-surface">
            <div className="df-workspace-topbar">
              <div className="df-workspace-search">
                <input
                  type="text"
                  placeholder="Search your workspace..."
                  aria-label="Search your workspace"
                />
              </div>

              <div className="df-workspace-topbar-right">
                {action}

                <div className="df-workspace-user-pill">
                  <div className="df-workspace-user-pill-avatar">
                    {initials}
                  </div>

                  <div className="df-workspace-user-pill-text">
                    {user.full_name}
                  </div>
                </div>
              </div>
            </div>

            <div className="df-workspace-content">
              <header className="df-workspace-header">
                <div>
                  <h1 className="df-workspace-title">
                    {title}
                  </h1>

                  <p className="df-workspace-subtitle">
                    {subtitle}
                  </p>
                </div>

                {action && (
                  <div className="df-workspace-action-slot">
                    {action}
                  </div>
                )}
              </header>

              {children}
            </div>
          </div>
        </main>
      </div>
    </>
  );
}