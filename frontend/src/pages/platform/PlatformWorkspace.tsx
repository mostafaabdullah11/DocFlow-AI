import { useEffect, useState } from "react";
import { NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useLanguage, useUiText } from "../../context/LanguageContext";
import { V22ThemeQuickToggle } from "../../context/ThemeContext";
import Brand from "../../components/common/Brand";
import ProtectedRoute from "../../components/auth/ProtectedRoute";
import { V22Icon } from "../../components/ui";
import type { V22IconName } from "../../components/ui";
import { platformService, usePlatformAvatarUrl } from "../../services/platformService";
import { useWorkspaceResource } from "../../components/workspace/WorkspaceUI";
import { defaultAuthenticatedPath, hasPermission, isSuperAdmin } from "../../types/auth";
import { PlatformCompanies, PlatformCompany, PlatformMembers, PlatformMonitoring, PlatformOverview, AuditEntries } from "./PlatformDirectory";
import { PlatformAnalytics, PlatformAudit, PlatformFinance } from "./PlatformReports";
import { PlatformProfile, PlatformSettings, PlatformStaff } from "./PlatformAccounts";
import { PlatformResource } from "./PlatformUI";

const pages = [
  { path: "", label: "Platform overview", permission: "platform:overview:view", icon: "dashboard", element: PlatformOverview },
  { path: "companies", label: "Companies", permission: "platform:companies:view", icon: "building", element: PlatformCompanies },
  { path: "users", label: "User directory", permission: "platform:users:view", icon: "team", element: PlatformMembers },
  { path: "finance", label: "Billing", permission: "platform:finance:view", icon: "financial-operations", element: PlatformFinance },
  { path: "analytics", label: "Analytics", permission: "platform:analytics:view", icon: "analytics", element: PlatformAnalytics },
  { path: "monitoring", label: "System monitoring", permission: "platform:overview:view", icon: "activity-log", element: PlatformMonitoring },
  { path: "audit", label: "Activity Log", permission: "platform:audit:view", icon: "activity-log", element: PlatformAudit },
  { path: "staff", label: "Platform Staff", permission: "platform:staff:manage", ownerOnly: true, icon: "team", element: PlatformStaff },
  { path: "settings", label: "Platform settings", permission: "platform:settings:manage", ownerOnly: true, icon: "settings", element: PlatformSettings },
  { path: "profile", label: "Profile", permission: "profile:self", icon: "user", element: PlatformProfile },
] as const satisfies readonly {
  path: string; label: string; permission: string; ownerOnly?: boolean; icon: V22IconName; element: React.ComponentType;
}[];

const getRecentActivity = (signal: AbortSignal) => platformService.auditLogs({ page_size: 5 }, signal);

function RecentActivity({ close }: { close: () => void }) {
  const t = useUiText();
  const resource = useWorkspaceResource(getRecentActivity);
  return <div id="platform-recent" className="absolute z-20 end-4 sm:end-0 top-full mt-2 w-[min(38rem,calc(100vw-2rem))] card-crisp p-4 space-y-3 shadow-dropdown" role="region" aria-label={t("Recent activity")}>
    <div className="flex items-center justify-between gap-2">
      <h2 className="font-semibold">{t("Recent activity")}</h2>
      <button type="button" className="df-btn" onClick={close}>{t("Close")}</button>
    </div>
    <PlatformResource {...resource}>{resource.data && <AuditEntries rows={resource.data.items} />}</PlatformResource>
    <NavLink className="text-sm font-semibold text-[var(--df-blue-text)]" to="/platform/audit" onClick={close}>{t("Open activity log")}</NavLink>
  </div>;
}

function PlatformShell() {
  const { user, logout } = useAuth();
  const { language, setLanguage } = useLanguage();
  const t = useUiText();
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [activityOpen, setActivityOpen] = useState(false);
  const profile = useWorkspaceResource(platformService.profile);
  const avatar = usePlatformAvatarUrl(user?.id, profile.data?.has_avatar ?? user?.has_avatar);
  const home = defaultAuthenticatedPath(user);
  const slug = pathname.split("/")[2] ?? "";
  const title = t(pages.find((page) => page.path === slug)?.label ?? "Platform workspace");

  useEffect(() => {
    const previousTitle = document.title;
    document.title = title + " · DocFlow AI";
    return () => { document.title = previousTitle; };
  }, [title]);

  return (
    <div className="min-h-screen bg-[var(--df-canvas)] text-[var(--df-text)] lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <aside id="platform-nav" className={"border-b lg:border-b-0 lg:border-e border-[var(--df-border)] bg-[var(--df-sidebar)] py-3 lg:sticky lg:top-0 lg:h-screen lg:overflow-auto " + (menuOpen ? "block" : "hidden lg:block")}>
        <div className="px-5 py-2"><Brand to={home} /></div>
        <nav aria-label={t("Platform navigation")} className="px-3 pt-2 space-y-1">
          {pages.filter((page) => hasPermission(user, page.permission) && (!("ownerOnly" in page) || isSuperAdmin(user))).map((page) => (
            <NavLink
              key={page.path}
              to={"/platform" + (page.path ? "/" + page.path : "")}
              end={!page.path}
              className={({ isActive }) => "flex min-h-10 items-center gap-3 rounded-xl px-3 text-sm font-semibold " + (isActive ? "bg-[var(--df-selected-bg)] text-[var(--df-blue-text)]" : "text-[var(--df-text-secondary)] hover:bg-[var(--df-hover)]")}
              onClick={() => setMenuOpen(false)}
            >
              <V22Icon name={page.icon} size={17} /><span>{t(page.label)}</span>
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0">
        <header className="relative z-10 border-b border-[var(--df-border)] bg-[var(--df-surface)] px-3 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <button type="button" className="df-btn !px-2 lg:hidden" aria-label={t("Platform navigation")} aria-expanded={menuOpen} aria-controls="platform-nav" onClick={() => setMenuOpen((open) => !open)}>
              <V22Icon name={menuOpen ? "close" : "menu"} size={18} />
            </button>
            <h1 className="font-bold text-base sm:text-xl">{title}</h1>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" className="df-btn !min-h-9 !px-2" aria-label={language === "ar" ? "Switch to English" : "التبديل إلى العربية"} onClick={() => setLanguage(language === "ar" ? "en" : "ar")}>{language === "ar" ? "EN" : "العربية"}</button>
            <V22ThemeQuickToggle />
            {hasPermission(user, "platform:audit:view") && <div className="lg:relative" onKeyDown={(event) => {
              if (event.key === "Escape" && activityOpen) {
                setActivityOpen(false);
                event.currentTarget.querySelector("button")?.focus();
              }
            }}>
              <button type="button" aria-label={t("Recent activity")} aria-expanded={activityOpen} aria-controls={activityOpen ? "platform-recent" : undefined} className="df-btn !min-h-9 !px-2" onClick={() => setActivityOpen((open) => !open)}><V22Icon name="bell" size={17} /></button>
              {activityOpen && <RecentActivity close={() => setActivityOpen(false)} />}
            </div>}
            <NavLink to="/platform/profile" className="df-btn !min-h-9 !px-2" aria-label={t("Profile")}>
              {avatar ? <img src={avatar} alt="" className="w-6 h-6 object-cover rounded-full" /> : <V22Icon name="user" size={17} />}
            </NavLink>
            <button type="button" className="df-btn !min-h-9 !px-2" aria-label={t("Sign out")} onClick={logout}><V22Icon name="logout" size={17} /></button>
          </div>
        </header>
        <main className="mx-auto max-w-[100rem] p-4 sm:p-6 space-y-5"><Outlet /></main>
      </div>
    </div>
  );
}

export default function PlatformWorkspace() {
  const { user } = useAuth();
  const home = defaultAuthenticatedPath(user);
  return <Routes>
    <Route element={<PlatformShell />}>
      {pages.map(({ path, permission, element: Page, ...page }) => (
        <Route key={path || "index"} element={<ProtectedRoute scope="platform" requiredPermissions={[permission]} allowedRoles={"ownerOnly" in page ? ["SUPER_ADMIN"] : undefined} />}>
          {path ? <Route path={path} element={<Page />} /> : <Route index element={<Page />} />}
        </Route>
      ))}
      <Route element={<ProtectedRoute scope="platform" requiredPermissions={["platform:companies:view"]} />}>
        <Route path="companies/:companyId" element={<PlatformCompany />} />
      </Route>
      <Route path="*" element={<Navigate to={home} replace />} />
    </Route>
  </Routes>;
}

