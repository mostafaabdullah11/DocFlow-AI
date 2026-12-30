import {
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

import { useAuth } from "../../context/AuthContext";
import { useLanguage, useUiText } from "../../context/LanguageContext";
import { V22ThemeQuickToggle } from "../../context/ThemeContext";
import { BrandImage } from "../common/Brand";
import Icon from "../common/Icon";
import type { IconName } from "../common/Icon";
import { V22Icon } from "../ui/V22Icons";
import type { V22IconName } from "../ui/V22Icons";
import NotificationBell from "../workspace/NotificationBell";
import LiveNotificationBell from "../workspace/LiveNotificationBell";
import {
  workspaceMode,
  isLiveWorkspace,
} from "../../services/workspaceService";
import { canManageEmail } from "../../services/emailService";
import { canManageUsers, hasPermission } from "../../types/auth";
import { confirmSignOut } from "../../hooks/useUnsavedChanges";

type Props = {
  active:
    | "dashboard"
    | "users"
    | "upload"
    | "documents"
    | "export"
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
  icon: V22IconName;
}

const sidebarPositions = new Map<string, number>();

export function EnterpriseIcon({
  name,
  size = 18,
}: {
  name: IconName;
  size?: number;
}) {
  if (name === "arrow-up") {
    return <V22Icon name="upload" size={size} />;
  }
  if (name === "arrow-down") {
    return <V22Icon name="export" size={size} />;
  }
  return <Icon name={name} size={size} />;
}

function buildNavigation(
  isAdmin: boolean,
  emailAllowed: boolean,
  teamAllowed: boolean,
  financialAdmin: boolean,
  exportAllowed: boolean,
): NavigationItem[] {
  const integrated = workspaceMode !== "demo";
  const local = workspaceMode === "local";

  const items: NavigationItem[] = [
    {
      id: "dashboard",
      label: isAdmin ? "Dashboard" : "My Dashboard",
      to: "/dashboard",
      icon: "dashboard",
    },
    {
      id: "upload",
      label: "Upload Documents",
      to: "/upload",
      icon: "upload",
    },
    {
      id: "library",
      label: isAdmin ? "Document Library" : "My Documents",
      to: "/documents",
      icon: "library",
    },
  ];

  if (integrated) {
    items.push(
      {
        id: "review",
        label: "AI Review Workspace",
        to: "/documents?bucket=review",
        icon: "review",
      },
      {
        id: "validation",
        label: "Validation Center",
        to: "/documents?bucket=warnings",
        icon: "validation",
      },
      {
        id: "duplicates",
        label: "Duplicate Detection",
        to: "/documents?bucket=duplicates",
        icon: "duplicates",
      },
    );
  }

  if (local && financialAdmin) {
    items.push(
      {
        id: "po-matching",
        label: "PO Matching",
        to: "/operations/intelligence",
        icon: "po-matching",
      },
      {
        id: "analytics",
        label: "Analytics & Reports",
        to: "/operations/business?tab=reports",
        icon: "analytics",
      },
    );
  }

  if (local) {
    items.push(
      {
        id: "financial-operations",
        label: "Financial Operations",
        to: "/operations",
        icon: "financial-operations",
      },
      {
        id: "business-workspace",
        label: "Business Workspace",
        to: "/operations/business",
        icon: "business-workspace",
      },
    );
  }

  if (isLiveWorkspace) {
    items.push({
      id: "business-workspace",
      label: "Business Workspace",
      to: "/operations/business",
      icon: "business-workspace",
    });
  }

  if (integrated && exportAllowed) {
    items.push({
      id: "export",
      label: "Export Center",
      to: "/export",
      icon: "export",
    });
  }

  if (emailAllowed) {
    items.push({
      id: "email",
      label: "Email Inbox",
      to: "/email",
      icon: "email",
    });
  }

  if (teamAllowed) {
    items.push({
      id: "team",
      label: "Team Management",
      to: "/admin/users",
      icon: "team",
    });
  }

  items.push({
    id: "settings",
    label: "Settings",
    to: "/settings",
    icon: "settings",
  });

  return items;
}

function translateNavigation(
  id: string,
  label: string,
  t: (key: string) => string,
) {
  const keys: Record<string, string> = {
    dashboard: label === "My Dashboard" ? "myDashboard" : "dashboard",
    upload: "upload",
    library: label === "My Documents" ? "myDocuments" : "documentLibrary",
    review: "review",
    validation: "validation",
    duplicates: "duplicates",
    analytics: "analytics",
    "financial-operations": "financial",
    "business-workspace": "business",
    export: "export",
    email: "email",
    team: "team",
    settings: "settings",
  };
  const key = keys[id];
  return key ? t(key) : id === "po-matching" ? t("poMatching") : label;
}

function GlobalSearch() {
  const uiText = useUiText();
  const location = useLocation();
  const navigate = useNavigate();

  const currentSearch =
    new URLSearchParams(location.search).get("search") ?? "";

  const [search, setSearch] = useState(currentSearch);
  const timeout = useRef<ReturnType<typeof setTimeout> | null>(null);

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
      "/documents" + (queryString ? `?${queryString}` : "");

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
      timeout.current = setTimeout(() => executeSearch(value), 180);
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
      className="hidden md:flex flex-1 min-w-[170px] max-w-[340px] mx-2 max-xl:order-last max-xl:basis-full max-xl:max-w-none"
      role="search"
      onSubmit={submit}
    >
      <div className="relative w-full">
        <V22Icon
          name="search"
          size={16}
          className="text-[#98A2B3] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
        />
        <input
          id="global-search-input"
          className="w-full h-10 ps-10 pe-4 text-[13px] bg-[#F9FAFB] border border-[#EAECF0] rounded-xl text-[#101828] placeholder:text-[var(--df-muted)] focus:outline-none focus:bg-white focus:border-[#1D63ED] focus:ring-2 focus:ring-[#1D63ED]/15 transition"
          type="search"
          aria-label={uiText("Search documents")}
          placeholder={uiText("Search documents, invoices, suppliers...")}
          value={search}
          onChange={(event) => changeSearch(event.target.value)}
        />
      </div>
    </form>
  );
}

function LanguageQuickToggle() {
  const { language, setLanguage } = useLanguage();
  const next = language === "ar" ? "en" : "ar";
  return (
    <button
      type="button"
      onClick={() => setLanguage(next)}
      aria-label={language === "ar" ? "Switch to English" : "التبديل إلى العربية"}
      title={language === "ar" ? "English" : "العربية"}
      className="inline-flex h-9 w-9 justify-center sm:w-auto sm:px-2.5 rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] text-[12px] font-semibold text-[#475467] items-center gap-1.5 shrink-0 transition"
    >
      <V22Icon name="globe" size={15} className="text-[#667085]" />
      <span className="hidden sm:inline">{language === "ar" ? "EN" : "عربي"}</span>
    </button>
  );
}

function UploadAction() {
  const uiText = useUiText();

  return (
    <Link
      to="/upload"
      id="header-cta-btn"
      aria-label={uiText("Upload Document")}
      title={uiText("Upload Document")}
      className="h-9 w-9 sm:w-auto px-0 sm:px-4 rounded-xl bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13px] font-semibold flex items-center justify-center gap-1.5 shadow-sm transition shrink-0"
    >
      <V22Icon name="plus" size={16} strokeWidth={2.2} />
      <span className="hidden sm:inline">{uiText("Upload Document")}</span>
    </Link>
  );
}

export default function AriesWorkspace({
  active,
  title,
  description,
  action,
  children,
}: Props) {
  const uiText = useUiText();
  const { user, isAdmin, logout } = useAuth();
  const { t } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const navigationRef = useRef<HTMLElement | null>(null);

  const accountKey = user?.id ?? "guest";

  const items = buildNavigation(
    isAdmin,
    isLiveWorkspace && canManageEmail(user?.role),
    canManageUsers(user),
    isAdmin,
    hasPermission(user, "exports:create"),
  );

  const local = workspaceMode === "local";
  const integrated = workspaceMode !== "demo";

  const initials = (user?.full_name || "User")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join("");

  useLayoutEffect(() => {
    const navigation = navigationRef.current;
    if (!navigation) return;
    navigation.scrollTop = sidebarPositions.get(accountKey) ?? 0;
  }, [accountKey]);

  useEffect(() => {
    if (!mobileOpen) return;

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    }

    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [mobileOpen]);

  function saveSidebarPosition() {
    if (!navigationRef.current) return;
    sidebarPositions.set(accountKey, navigationRef.current.scrollTop);
  }

  function isSelected(item: NavigationItem) {
    const [path, query] = item.to.split("?");
    const params = new URLSearchParams(location.search);

    if (path === "/documents") {
      const insideDocuments =
        location.pathname === "/documents" ||
        location.pathname.startsWith("/documents/");

      if (!insideDocuments) return false;

      const bucket = params.get("bucket");

      if (query) {
        const selectedBucket = new URLSearchParams(query).get("bucket");
        return location.pathname === path && bucket === selectedBucket;
      }

      return !bucket || !["review", "warnings", "duplicates"].includes(bucket);
    }

    if (path === "/operations/business") {
      if (location.pathname !== path && !location.pathname.startsWith("/operations/business/")) {
        return false;
      }
      if (isLiveWorkspace) return true;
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
    if (!confirmSignOut()) return;
    sidebarPositions.delete(accountKey);
    logout();
    navigate("/login", { replace: true });
  }

  const actionIsUpload =
    isValidElement<{ to?: string }>(action) && action.props.to === "/upload";

  return (
    <div
      id="app-shell"
      className="flex min-h-screen w-full bg-[#F8FAFC] text-[#101828]"
      data-page={active}
    >
      {mobileOpen && (
        <div
          role="presentation"
          aria-hidden="true"
          className="fixed inset-0 z-40 bg-slate-900/35 backdrop-blur-[1px] lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        id="sidebar"
        data-mobile-open={mobileOpen}
        className="fixed lg:sticky top-0 start-0 z-50 h-screen w-[248px] shrink-0 bg-white border-e border-[#EAECF0] flex flex-col justify-between max-lg:transition-transform max-lg:duration-200 lg:translate-x-0"
      >
        <div className="p-3.5 pb-2 flex-1 flex flex-col min-h-0">
          <div className="flex items-center justify-between gap-1.5 shrink-0">
            <Link
              to="/dashboard"
              id="workspace-switcher-btn"
              className="min-w-0 flex-1 min-h-[50px] flex items-center justify-between px-2.5 py-1.5 rounded-xl hover:bg-[#F8FAFC] transition border border-transparent hover:border-[#EAECF0]"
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

            <button
              type="button"
              className="lg:hidden w-8 h-8 rounded-lg border border-[#EAECF0] bg-white text-[#475467] hover:bg-[#F8FAFC] flex items-center justify-center shrink-0"
              aria-label={uiText("Close navigation")}
              onClick={() => setMobileOpen(false)}
            >
              <V22Icon name="close" size={16} />
            </button>
          </div>

          <nav
            id="sidebar-nav"
            ref={navigationRef}
            className="mt-3 space-y-0.5 overflow-y-auto flex-1 pr-0.5"
            aria-label={uiText("Main navigation")}
            onScroll={saveSidebarPosition}
            style={{
              scrollBehavior: "auto",
              overflowAnchor: "none",
            }}
          >
            {items.map((item) => {
              const selected = isSelected(item);
              const label = translateNavigation(item.id, item.label, t);
              const activeClass = selected
                ? "nav-pill-active"
                : "text-[#475467] hover:bg-[#F8FAFC] hover:text-[#101828]";

              return (
                <button
                  key={item.id}
                  type="button"
                  title={label}
                  aria-current={selected ? "page" : undefined}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-[10px] text-[13px] font-medium transition cursor-pointer ${activeClass}`}
                  onClick={() => navigateTo(item.to)}
                >
                  <V22Icon
                    name={item.icon}
                    size={18}
                    className={selected ? "text-white" : "text-[#667085]"}
                  />
                  <span className="truncate">{label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <footer className="p-3 border-t border-[#EAECF0] bg-[#FCFCFD] shrink-0">
          <div className="flex items-center justify-between gap-2 px-2 py-1.5 rounded-xl hover:bg-[#F2F4F7] transition">
            <Link
              to="/settings"
              onClick={() => {
                saveSidebarPosition();
                setMobileOpen(false);
              }}
              className="flex items-center gap-2.5 min-w-0 flex-1 focus:outline-none"
            >
              <div
                id="user-avatar"
                className={`w-8 h-8 rounded-full text-white text-xs font-bold flex items-center justify-center shrink-0 overflow-hidden ${
                  isAdmin ? "bg-[#1D63ED]" : "bg-emerald-600"
                }`}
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
            </Link>

            <button
              type="button"
              className="shrink-0 p-1.5 text-[#667085] hover:text-red-600 rounded-lg hover:bg-red-50 transition cursor-pointer"
              title={uiText("Sign Out")}
              aria-label={uiText("Sign out")}
              onClick={signOut}
            >
              <V22Icon name="logout" size={16} strokeWidth={2} />
            </button>
          </div>
        </footer>
      </aside>

      <div className="flex-1 flex flex-col min-w-0 max-w-full overflow-x-clip">
        <header className="sticky top-0 z-30 min-h-[64px] sm:min-h-[68px] py-2 w-full max-w-full flex-wrap bg-white border-b border-[#EAECF0] px-3 sm:px-5 lg:px-7 flex items-center justify-between gap-2 sm:gap-3">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1 md:flex-initial md:min-w-[125px] max-sm:contents">
            <button
              type="button"
              className="lg:hidden p-2 rounded-lg border border-[#EAECF0] text-[#475467] hover:bg-[#F8FAFC] shrink-0"
              aria-label={uiText("Open navigation")}
              aria-expanded={mobileOpen}
              aria-controls="sidebar"
              onClick={() => setMobileOpen(true)}
            >
              <V22Icon name="menu" size={20} strokeWidth={2} />
            </button>

            <div className="min-w-0 flex-1 max-sm:order-last max-sm:basis-full">
              <h1
                id="page-title"
                className="text-[15px] sm:text-[18px] lg:text-[20px] font-bold text-[#101828] tracking-tight leading-snug break-words"
              >
                {title}
              </h1>
            </div>
          </div>

          {integrated && <GlobalSearch key={location.pathname} />}

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0 ms-auto">
            <LanguageQuickToggle />
            <V22ThemeQuickToggle />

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
          className="flex-1 p-4 lg:p-7 pb-20 lg:pb-24 max-w-[1600px] w-full mx-auto view-enter"
          aria-label={description || title}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
