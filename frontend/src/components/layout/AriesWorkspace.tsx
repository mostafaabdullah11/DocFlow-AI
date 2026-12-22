import { useUiText } from "../../context/LanguageContext";

import {
  Fragment,
  isValidElement,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import type { FormEvent, ReactNode } from "react";

import {
  Link,
  useLocation,
  useNavigate,
} from "react-router-dom";

import { navigationIcons } from "virtual:docflow-gui";

import { useAuth } from "../../context/AuthContext";
import { BrandImage } from "../common/Brand";

import Icon from "../common/Icon";
import type { IconName } from "../common/Icon";

import NotificationBell from "../workspace/NotificationBell";
import LiveNotificationBell from "../workspace/LiveNotificationBell";

import {
  workspaceMode,
  isLiveWorkspace,
} from "../../services/workspaceService";

import { canManageEmail } from "../../services/emailService";
import { canManageUsers, hasPermission } from "../../types/auth";
import { confirmSignOut } from "../../hooks/useUnsavedChanges";
import { useLanguage } from "../../context/LanguageContext";

type Props = {
  active:
    | "dashboard"
    | "users"
    | "upload"
    | "documents"
    | "operations"
    | "intelligence"
    | "business"
    | "email"
    | "settings";

  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
};

interface NavigationItem {
  id: string;
  label: string;
  to: string;
  fallbackIcon: IconName;
}

const sidebarPositions = new Map<string, number>();

export function EnterpriseIcon({
  name,
  size = 18,
}: {
  name: IconName;
  size?: number;
}) {
  if (
    name === "arrow-up" ||
    name === "arrow-down"
  ) {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M4 16v2a2 2 0 002 2h12a2 2 0 002-2v-2" />

        {name === "arrow-up" ? (
          <path d="M12 4v12m0-12l-4 4m4-4l4 4" />
        ) : (
          <path d="M12 4v12m-4-4l4 4 4-4" />
        )}
      </svg>
    );
  }

  return <Icon name={name} size={size} />;
}

function NavigationIcon({
  item,
  selected,
}: {
  item: NavigationItem;
  selected: boolean;
}) {
  const markup = navigationIcons[item.id];

  if (!markup) {
    return (
      <Icon
        name={item.fallbackIcon}
        size={18}
        className={
          selected
            ? "shrink-0 text-white"
            : "shrink-0 text-[#667085]"
        }
      />
    );
  }

  return (
    <svg
      className={[
        "w-[18px]",
        "h-[18px]",
        "shrink-0",
        selected
          ? "text-white"
          : "text-[#667085]",
      ].join(" ")}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      viewBox="0 0 24 24"
      aria-hidden="true"
      dangerouslySetInnerHTML={{
        __html: markup,
      }}
    />
  );
}

function buildNavigation(
  isAdmin: boolean,
  emailAllowed: boolean,
  teamAllowed: boolean,
  financialAdmin: boolean,
  exportAllowed: boolean,
): NavigationItem[] {
  const integrated =
    workspaceMode !== "demo";

  const local =
    workspaceMode === "local";

  const items: NavigationItem[] = [
    {
      id: "dashboard",
      label: isAdmin ? "Dashboard" : "My Dashboard",
      to: "/dashboard",
      fallbackIcon: "dashboard",
    },
    {
      id: "upload",
      label: "Upload Documents",
      to: "/upload",
      fallbackIcon: "arrow-up",
    },
    {
      id: "library",
      label: isAdmin
        ? "Document Library"
        : "My Documents",
      to: "/documents",
      fallbackIcon: "file",
    },
  ];

  if (integrated) {
    items.push(
      {
        id: "review",
        label: "AI Review Workspace",
        to: "/documents?bucket=review",
        fallbackIcon: "bolt",
      },
      {
        id: "validation",
        label: "Validation Center",
        to: "/documents?bucket=warnings",
        fallbackIcon: "check-circle",
      },
      {
        id: "duplicates",
        label: "Duplicate Detection",
        to: "/documents?bucket=duplicates",
        fallbackIcon: "files",
      },
    );
  }

  if (local && financialAdmin) {
    items.push(
      {
        id: "po-matching",
        label: "PO Matching",
        to: "/operations/intelligence",
        fallbackIcon: "layers",
      },
      {
        id: "analytics",
        label: "Analytics & Reports",
        to: "/operations/business?tab=reports",
        fallbackIcon: "activity",
      },
    );
  }

  if (local) {
    items.push(
      {
        id: "financial-operations",
        label: "Financial Operations",
        to: "/operations",
        fallbackIcon: "layers",
      },
      {
        id: "business-workspace",
        label: "Business Workspace",
        to: "/operations/business",
        fallbackIcon: "building",
      },
    );
  }

  if (integrated && exportAllowed) {
    items.push({
      id: "export",
      label: "Export Center",
      to: "/export",
      fallbackIcon: "arrow-down",
    });
  }

  if (isLiveWorkspace) {
    items.push({
      id: "business-workspace",
      label: "Business Workspace",
      to: "/operations/business",
      fallbackIcon: "building",
    });
  }

  if (emailAllowed) {
    items.push({
      id: "email",
      label: "Email Inbox",
      to: "/email",
      fallbackIcon: "mail",
    });
  }

  if (teamAllowed) {
    items.push({
      id: "team",
      label: "Team Management",
      to: "/admin/users",
      fallbackIcon: "users",
    });
  }

  items.push({
    id: "settings",
    label: "Settings",
    to: "/settings",
    fallbackIcon: "settings",
  });

  const groups = ["navOverview", "navDocuments", "navBusiness", "navAdministration"];
  return items.sort((a, b) => groups.indexOf(navigationGroup(a.id)) - groups.indexOf(navigationGroup(b.id)));
}

function GlobalSearch() {
  const uiText = useUiText();

  const location = useLocation();
  const navigate = useNavigate();

  const currentSearch =
    new URLSearchParams(location.search)
      .get("search") ?? "";

  const [search, setSearch] =
    useState(currentSearch);

  const timeout = useRef<
    ReturnType<typeof setTimeout> | null
  >(null);

  useEffect(() => {
    return () => {
      if (timeout.current !== null) {
        clearTimeout(timeout.current);
      }
    };
  }, []);

  function executeSearch(value: string) {
    const query = value.trim();

    const nextParams =
      location.pathname === "/documents"
        ? new URLSearchParams(location.search)
        : new URLSearchParams();

    if (query) {
      nextParams.set("search", query);
    } else {
      nextParams.delete("search");
    }

    nextParams.delete("page");

    const queryString = nextParams.toString();

    const destination =
      "/documents" +
      (queryString ? `?${queryString}` : "");

    navigate(destination, {
      replace: location.pathname === "/documents",
    });
  }

  function changeSearch(value: string) {
    setSearch(value);

    if (timeout.current !== null) {
      clearTimeout(timeout.current);
    }

    if (
      value.trim().length >= 2 ||
      location.pathname === "/documents"
    ) {
      timeout.current = setTimeout(
        () => executeSearch(value),
        180,
      );
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (timeout.current !== null) {
      clearTimeout(timeout.current);

      timeout.current = null;
    }

    executeSearch(search);
  }

  return (
    <form
      className="hidden md:flex flex-1 max-w-[380px] mx-4"
      role="search"
      onSubmit={submit}
    >
      <div className="relative w-full">
        <svg
          className="w-4 h-4 text-[#98A2B3] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          viewBox="0 0 24 24"
          aria-hidden="true"
        >
          <path
            d="M21 21l-4.35-4.35M11 19a8 8 0 100-16 8 8 0 000 16z"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>

        <input
          id="global-search-input"
          className="w-full h-10 pl-10 pr-4 text-[13px] bg-[#F9FAFB] border border-[#EAECF0] rounded-xl text-[#101828] placeholder-[#98A2B3] focus:outline-none focus:bg-white focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15 transition"
          type="search"
          aria-label={uiText("Search documents")}
          placeholder={uiText("Search documents, invoices, suppliers...")}
          value={search}
          onChange={event =>
            changeSearch(event.target.value)
          }
        />
      </div>
    </form>
  );
}

function UploadAction() {
  const uiText = useUiText();

  return (
    <Link
      to="/upload"
      id="header-cta-btn"
      className="h-9 px-3.5 sm:px-4 rounded-xl bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13px] font-semibold flex items-center gap-1.5 shadow-sm transition"
    >
      <svg
        className="w-4 h-4"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <path
          d="M12 4v16m8-8H4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <span className="hidden sm:inline">{uiText("Upload Document")}</span>

      <span className="sm:hidden">{uiText("Upload")}</span>
    </Link>
  );
}

function navigationGroup(id: string) {
  if (id === "dashboard") return "navOverview";
  if (["upload", "library", "review", "validation", "duplicates", "export", "email"].includes(id)) return "navDocuments";
  if (id === "team" || id === "settings") return "navAdministration";
  return "navBusiness";
}

function translateNavigation(id: string, label: string, t: (key: string) => string) {
  const keys: Record<string, string> = {
    dashboard: label === "My Dashboard" ? "myDashboard" : "dashboard", upload: "upload",
    library: label === "My Documents" ? "myDocuments" : "documentLibrary",
    review: "review", validation: "validation", duplicates: "duplicates",
    analytics: "analytics", "financial-operations": "financial",
    "business-workspace": "business", export: "export", email: "email",
    team: "team", settings: "settings",
  };
  const key = keys[id];
  return key ? t(key) : id === "po-matching" ? t("poMatching") : label;
}

export default function AriesWorkspace({
  active,
  title,
  description,
  action,
  children,
}: Props) {
  const uiText = useUiText();

  const {
    user,
    isAdmin,
    logout,
  } = useAuth();
  const { t } = useLanguage();

  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] =
    useState(false);

  const navigationRef =
    useRef<HTMLElement | null>(null);

  const accountKey =
    user?.id ?? "guest";

  const items = buildNavigation(
    isAdmin,
    isLiveWorkspace && canManageEmail(user?.role),
    canManageUsers(user),
    isAdmin,
    hasPermission(user, "exports:create"),
  );

  const local =
    workspaceMode === "local";

  const integrated =
    workspaceMode !== "demo";

  const initials = (user?.full_name || "User")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map(word =>
      word.charAt(0).toUpperCase()
    )
    .join("");

  useLayoutEffect(() => {
    const navigation = navigationRef.current;

    if (!navigation) {
      return;
    }

    navigation.scrollTop =
      sidebarPositions.get(accountKey) ?? 0;

  }, [accountKey]);

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    }

    document.addEventListener(
      "keydown",
      closeOnEscape,
    );

    return () => {
      document.removeEventListener(
        "keydown",
        closeOnEscape,
      );
    };

  }, [mobileOpen]);

  function saveSidebarPosition() {
    if (!navigationRef.current) {
      return;
    }

    sidebarPositions.set(
      accountKey,
      navigationRef.current.scrollTop,
    );
  }

  function isSelected(item: NavigationItem) {
    const [path, query] = item.to.split("?");

    const params =
      new URLSearchParams(location.search);

    if (path === "/documents") {
      const insideDocuments =
        location.pathname === "/documents" ||
        location.pathname.startsWith("/documents/");

      if (!insideDocuments) {
        return false;
      }

      const bucket = params.get("bucket");

      if (query) {
        const selectedBucket =
          new URLSearchParams(query).get("bucket");

        return (
          location.pathname === path &&
          bucket === selectedBucket
        );
      }

      return (
        !bucket ||
        ![
          "review",
          "warnings",
          "duplicates",
        ].includes(bucket)
      );
    }

    if (path === "/operations/business") {
      if (location.pathname !== path) {
        return false;
      }

      if (isLiveWorkspace) {
        return true;
      }

      return query
        ? params.get("tab") === "reports"
        : params.get("tab") !== "reports";
    }

    return location.pathname === path;
  }

  function navigateTo(destination: string) {
    saveSidebarPosition();

    setMobileOpen(false);

    navigate(destination);
  }

  function signOut() {
    if (!confirmSignOut()) {
      return;
    }

    sidebarPositions.delete(accountKey);

    logout();

    navigate("/login", {
      replace: true,
    });
  }

  const actionIsUpload =
    isValidElement<{ to?: string }>(action) &&
    action.props.to === "/upload";

  return (
    <div
      id="app-shell"
      className="flex min-h-screen w-full"
      data-page={active}
    >
      {mobileOpen && (
        <button
          type="button"
          className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden"
          aria-label={uiText("Close navigation")}
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        id="sidebar"
        data-mobile-open={mobileOpen}
        className={[
          "fixed",
          "lg:sticky",
          "top-0",
          "left-0",
          "z-50",
          "h-screen",
          "w-[248px]",
          "shrink-0",
          "bg-white",
          "border-r",
          "border-[#EAECF0]",
          "flex",
          "flex-col",
          "justify-between",
          "transition-transform",
          "duration-200",
          "lg:translate-x-0",
          mobileOpen ? "" : "-translate-x-full",
        ].join(" ")}
      >
        <div className="p-4">
          <div className="relative">
            <Link
              to="/dashboard"
              id="workspace-switcher-btn"
              className="w-full flex items-center justify-between px-2.5 py-2 rounded-xl hover:bg-[#F8FAFC] transition border border-transparent hover:border-[#EAECF0]"
              aria-label={uiText("DocFlow AI home")}
              onClick={() => {
                saveSidebarPosition();
                setMobileOpen(false);
              }}
            >
              <div className="flex items-center min-w-0 flex-1">
                <BrandImage />
              </div>
            </Link>
          </div>

          <nav
            id="sidebar-nav"
            ref={navigationRef}
            className="mt-4 space-y-1 overflow-y-auto max-h-[calc(100vh-210px)] pr-1"
            aria-label={uiText("Main navigation")}
            onScroll={saveSidebarPosition}
            style={{
              scrollBehavior: "auto",
              overflowAnchor: "none",
            }}
          >
            {items.map((item, index) => {
              const selected = isSelected(item);

              const activeClass = selected
                ? "nav-pill-active"
                : "text-[#475467] hover:bg-[#F8FAFC] hover:text-[#101828]";

              return (
                <Fragment key={item.id}>
                {(index === 0 || navigationGroup(items[index - 1].id) !== navigationGroup(item.id)) && (
                  <p className="df-nav-group">{t(navigationGroup(item.id))}</p>
                )}
                <button
                  type="button"
                  title={translateNavigation(item.id, item.label, t)}
                  aria-current={
                    selected ? "page" : undefined
                  }
                  className={[
                    "w-full",
                    "flex",
                    "items-center",
                    "gap-3",
                    "px-3",
                    "py-2.5",
                    "rounded-[10px]",
                    "text-[13.5px]",
                    "font-medium",
                    "transition",
                    "cursor-pointer",
                    activeClass,
                  ].join(" ")}
                  onClick={() =>
                    navigateTo(item.to)
                  }
                >
                  <NavigationIcon
                    item={item}
                    selected={selected}
                  />

                  <span className="truncate">
                    {translateNavigation(item.id, item.label, t)}
                  </span>
                </button>
                </Fragment>
              );
            })}
          </nav>
        </div>

        <footer className="p-3 border-t border-[#EAECF0] bg-[#FCFCFD]">
          <div className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl hover:bg-[#F2F4F7] transition">
            <div className="flex items-center gap-2.5 min-w-0 flex-1">
              <div
                id="user-avatar"
                className={[
                  "w-8",
                  "h-8",
                  "rounded-full",
                  "text-white",
                  "text-xs",
                  "font-bold",
                  "flex",
                  "items-center",
                  "justify-center",
                  "shrink-0",
                  "overflow-hidden",
                  isAdmin
                    ? "bg-[#1D63ED]"
                    : "bg-emerald-600",
                ].join(" ")}
              >
                {initials}
              </div>

              <div className="min-w-0">
                <div
                  id="user-name"
                  className="text-[13px] font-semibold text-[#101828] truncate"
                  title={user?.full_name}
                >
                  {user?.full_name}
                </div>

                <div
                  id="user-email"
                  className="text-[11px] text-[#667085] truncate"
                  title={user?.email}
                >
                  {user?.email}
                </div>
              </div>
            </div>

            <button
              type="button"
              className="shrink-0 p-1.5 text-[#667085] hover:text-red-600 rounded-lg hover:bg-red-50 transition cursor-pointer"
              title={uiText("Sign Out")}
              aria-label={uiText("Sign out")}
              onClick={signOut}
            >
              <svg
                className="w-4 h-4"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
          </div>
        </footer>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-[68px] bg-white border-b border-[#EAECF0] px-4 lg:px-7 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              className="lg:hidden p-2 rounded-lg border border-[#EAECF0] text-[#475467] hover:bg-[#F8FAFC]"
              aria-label={uiText("Open navigation")}
              aria-expanded={mobileOpen}
              aria-controls="sidebar"
              onClick={() => setMobileOpen(true)}
            >
              <svg
                className="w-5 h-5"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path
                  d="M4 6h16M4 12h16M4 18h16"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            <div className="min-w-0">
              <h1
                id="page-title"
                className="text-[18px] lg:text-[20px] font-bold text-[#101828] tracking-tight truncate"
              >
                {title}
              </h1>
            </div>
          </div>

          {integrated && (
            <GlobalSearch
              key={location.pathname}
            />
          )}

          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {local && user && (
              <NotificationBell
                key={`${user.company_id}:${user.id}:${user.role}`}
              />
            )}

            {isLiveWorkspace && user && (
              <LiveNotificationBell
                key={`${user.company_id}:${user.id}:${user.role}`}
              />
            )}

            {action && !actionIsUpload && action}

            <UploadAction />
          </div>
        </header>

        <main
          id="main-view"
          className="flex-1 p-4 lg:p-7 max-w-[1600px] w-full mx-auto"
          aria-label={description || title}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
