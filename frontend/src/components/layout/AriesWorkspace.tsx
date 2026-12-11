import { useState } from "react";

import type { ReactNode } from "react";

import {
  NavLink,
  useNavigate,
} from "react-router-dom";

import { useAuth } from "../../context/AuthContext";

import AriesIcon from "../common/AriesIcon";
import { isLiveWorkspace } from "../../services/workspaceService";
import { canManageEmail } from "../../services/emailService";

import {
  confirmSignOut,
} from "../../hooks/useUnsavedChanges";


type Props = {

  active:
  | "dashboard"
  | "users"
  | "upload"
  | "documents"
  | "email";

  title: string;

  description?: string;

  action?: ReactNode;

  children: ReactNode;

};


export default function AriesWorkspace({
  active,
  title,
  description,
  action,
  children,
}: Props) {

  const {
    user,
    isAdmin,
    logout,
  } = useAuth();

  const navigate = useNavigate();

  const [open, setOpen] = useState(false);

  const initials = (user?.full_name ?? "U")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map(part => part[0]?.toUpperCase() ?? "")
    .join("");


  function signOut() {

    if (!confirmSignOut()) {
      return;
    }

    logout();

    navigate("/login", {
      replace: true,
    });

  }


  const navItems = [

    {
      id: "dashboard",
      to: "/dashboard",
      label: "Dashboard",
      icon: "home" as const,
    },

    {
      id: "upload",
      to: "/upload",
      label: "Upload Document",
      icon: "briefcase" as const,
    },

    {
      id: "documents",
      to: "/documents",
      label: "Documents",
      icon: "briefcase" as const,
    },

    ...(isLiveWorkspace && canManageEmail(user?.role) ? [{
      id: "email", to: "/email", label: "Email Inbox", icon: "briefcase" as const,
    }] : []),

    ...(isAdmin ? [

      {
        id: "users",
        to: "/admin/users",
        label: "Team Management",
        icon: "users" as const,
      },

    ] : []),

  ];


  return (

    <div className="aries-app">

      {open && (

        <button
          type="button"
          className="aries-backdrop"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        />

      )}

      <aside
        className={`aries-sidebar ${open ? "aries-sidebar--open" : ""}`}
      >

        <div className="aries-brand">

          <span className="aries-logo">
            <AriesIcon name="sparkle" size={21} />
          </span>

          <span>
            DocFlow <b>AI</b>
          </span>

          <button
            type="button"
            className="aries-mobile-close"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >

            <AriesIcon name="close" />

          </button>

        </div>

        <span className="aries-nav-caption">
          WORKSPACE
        </span>

        <nav
          className="aries-nav"
          aria-label="Main navigation"
        >

          {navItems.map(item => (

            <NavLink
              key={item.id}
              to={item.to}
              onClick={() => setOpen(false)}
              className={`aries-nav-link ${active === item.id ? "aries-nav-active" : ""}`}
            >

              <AriesIcon name={item.icon} />

              {item.label}

            </NavLink>

          ))}

        </nav>

        <div className="aries-sidebar-bottom">

          <div className="aries-user-mini">

            <span className="aries-avatar">
              {initials}
            </span>

            <span className="aries-user-mini-copy">

              <strong>
                {user?.full_name}
              </strong>

              <small>

                {isAdmin
                  ? "Administrator"
                  : "Employee"}

              </small>

            </span>

          </div>

          <button
            type="button"
            className="aries-signout"
            onClick={signOut}
          >

            <AriesIcon
              name="logout"
              size={17}
            />

            Sign out

          </button>

        </div>

      </aside>


      <div className="aries-main-area">

        <header className="aries-topbar">

          <div className="aries-crumbs">

            <button
              type="button"
              className="aries-menu-button"
              onClick={() => setOpen(true)}
              aria-label="Open navigation"
            >

              <AriesIcon name="menu" />

            </button>

            <span>Workspace</span>

            <AriesIcon
              name="chevron"
              size={15}
            />

            <b>{title}</b>

          </div>


          <div className="aries-top-user">

            <span className="aries-connected">

              <span />

              Active account

            </span>

            <span className="aries-avatar aries-avatar--top">
              {initials}
            </span>

            <span className="aries-top-identity">

              <strong>
                {user?.full_name}
              </strong>

              <small>

                {isAdmin
                  ? "Administrator"
                  : "Employee"}

              </small>

            </span>

          </div>

        </header>


        <main className="aries-content">

          <div className="aries-page-heading">

            <div>

              <div className="aries-eyebrow">

                DOCFLOW AI /{" "}

                {active === "dashboard"
                  ? "OVERVIEW"
                  : active === "upload"
                    ? "DOCUMENT UPLOAD"
                    : active === "documents"
                      ? "DOCUMENT LIBRARY"
                      : active === "email" ? "EMAIL INBOX" : "TEAM"}

              </div>

              <h1>{title}</h1>

              {description && (
                <p>{description}</p>
              )}

            </div>

            {action && (

              <div className="aries-heading-action">
                {action}
              </div>

            )}

          </div>

          {children}

          <footer className="aries-footer">

            © {new Date().getFullYear()} DocFlow AI

            {" · "}Company workspace

          </footer>

        </main>

      </div>

    </div>

  );

}