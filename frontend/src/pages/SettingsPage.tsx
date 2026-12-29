import { Link, useSearchParams } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { useAuth } from "../context/AuthContext";
import { ThemeControl } from "../context/ThemeContext";
import { isLiveWorkspace } from "../services/workspaceService";
import { AccountPanel, CompanySettings } from "./LiveAccountPanel";
import SecurityPanel from "./SecurityPanel";
import { useLanguage, useUiText } from "../context/LanguageContext";
import type { AppLanguage } from "../context/LanguageContext";
import { hasPermission } from "../types/auth";
import { TonedIcon, V22Icon } from "../components/ui";
import type { V22IconName } from "../components/ui";

function twoLetterInitials(name: string | undefined): string {
  const cleaned = (name || "User").trim();
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return cleaned.slice(0, 2).toUpperCase() || "US";
}

export default function SettingsPage() {
  const { user } = useAuth();
  const uiText = useUiText();
  const { language, setLanguage, t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  const available: { id: string; label: string; icon: V22IconName }[] = [
    { id: "appearance", label: t("appearance"), icon: "settings" },
    { id: "language", label: t("language"), icon: "globe" },
    {
      id: "profile",
      label: tr("Profile & password", "الملف الشخصي وكلمة المرور"),
      icon: "user",
    },
    {
      id: "security",
      label: tr("Security & sessions", "الأمان والجلسات"),
      icon: "shield",
    },
    {
      id: "notifications",
      label: tr("Notifications", "الإشعارات"),
      icon: "bell",
    },
    ...(hasPermission(user, "company:settings")
      ? [
          {
            id: "company",
            label: tr("Company policies", "سياسات الشركة"),
            icon: "building" as const,
          },
        ]
      : []),
    {
      id: "legal",
      label: tr("Legal information", "المعلومات القانونية"),
      icon: "file",
    },
  ];

  const requested = params.get("section") || "appearance";
  const section = available.find((item) => item.id === requested);
  const requiresLive = [
    "profile",
    "security",
    "notifications",
    "company",
  ].includes(requested);

  return (
    <AriesWorkspace
      active="settings"
      title={t("settings")}
      description={t("manageAccount")}
    >
      <div className="space-y-5">
        {/* TOP PROFILE IDENTITY BANNER (Fixes 2-letter avatar NM parity) */}
        <section className="card-crisp p-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[17px] font-bold text-[#101828]">
              {t("settings")}
            </h2>
            <p className="text-[13px] text-[#667085] mt-0.5">
              {t("profileAppearance")}
            </p>
          </div>

          <div className="flex items-center gap-3 rounded-xl bg-[#F8FAFC] border border-[#EAECF0] px-3.5 py-2.5">
            <span
              className="dfv-avatar !w-10 !h-10 !text-[12.5px] shrink-0"
              data-tone="blue"
            >
              {twoLetterInitials(user?.full_name)}
            </span>
            <div className="min-w-0">
              <strong className="text-[13.5px] font-bold text-[#101828] block truncate">
                <bdi>{user?.full_name}</bdi>
              </strong>
              <small className="text-[12px] text-[#667085] block truncate">
                <bdi>{user?.email}</bdi>
              </small>
            </div>
            {user?.role && (
              <span className="ms-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200">
                {uiText(user.role)}
              </span>
            )}
          </div>
        </section>

        {/* SETTINGS 12-COL SPLIT LAYOUT */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <nav
            className="lg:col-span-3 card-crisp p-2.5 space-y-1"
            aria-label={t("settings")}
          >
            {available.map((item) => {
              const active = requested === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-current={active ? "page" : undefined}
                  onClick={() => setParams({ section: item.id })}
                  className={`w-full min-h-[40px] px-3 py-2 rounded-xl flex items-center gap-2.5 text-[13px] font-semibold text-start transition-colors ${
                    active
                      ? "bg-[#1D63ED] text-white shadow-xs"
                      : "text-[#475467] hover:bg-[#F8FAFC] hover:text-[#101828]"
                  }`}
                >
                  <V22Icon
                    name={item.icon}
                    size={17}
                    className={active ? "text-white" : "text-[#667085]"}
                  />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          <section
            className="lg:col-span-9 card-crisp p-6 space-y-5"
            aria-label={section?.label || t("settings")}
          >
            {!section ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
              >
                {tr(
                  "This settings section is unavailable for your role.",
                  "هذا القسم من الإعدادات غير متاح لصلاحيتك.",
                )}
              </div>
            ) : requiresLive && !isLiveWorkspace ? (
              <div className="space-y-4">
                <div className="flex items-center gap-3 pb-3 border-b border-[#EAECF0]">
                  <TonedIcon name={section.icon} tone="blue" />
                  <h3 className="text-[16px] font-bold text-[#101828]">
                    {section.label}
                  </h3>
                </div>
                <div
                  className="rounded-xl border border-blue-200 bg-[#EFF6FF] p-4 flex items-start gap-3 text-[13px] text-[#1D4ED8]"
                  role="status"
                >
                  <V22Icon
                    name="info"
                    size={17}
                    className="text-[#1D63ED] shrink-0 mt-0.5"
                  />
                  <span>{t("liveOnly")}</span>
                </div>
              </div>
            ) : (
              <>
                <div className="flex items-center gap-3 pb-3 border-b border-[#EAECF0]">
                  <TonedIcon name={section.icon} tone="blue" />
                  <h3 className="text-[16px] font-bold text-[#101828]">
                    {section.label}
                  </h3>
                </div>

                {requested === "appearance" && (
                  <div className="space-y-4">
                    <p className="text-[13px] text-[#667085]">
                      {t("chooseTheme")}
                    </p>
                    <ThemeControl />
                  </div>
                )}

                {requested === "language" && (
                  <div className="space-y-4">
                    <p className="text-[13px] text-[#667085]">
                      {t("languageDescription")}
                    </p>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                      {[
                        {
                          code: "en" as AppLanguage,
                          name: "English",
                          dirLabel: "Left-to-Right (LTR)",
                        },
                        {
                          code: "ar" as AppLanguage,
                          name: "العربية",
                          dirLabel: "من اليمين لليسار (RTL)",
                        },
                      ].map((opt) => {
                        const active = language === opt.code;
                        return (
                          <button
                            key={opt.code}
                            type="button"
                            aria-pressed={active}
                            onClick={() => setLanguage(opt.code)}
                            className="df-choice-card p-4 text-start"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <strong className="text-[14.5px] font-bold text-[#101828]">
                                {opt.name}
                              </strong>
                              {active && (
                                <V22Icon
                                  name="check"
                                  size={16}
                                  className="text-[#1D63ED]"
                                />
                              )}
                            </div>
                            <small className="block mt-1 text-[12px] text-[#667085]">
                              {opt.dirLabel}
                            </small>
                          </button>
                        );
                      })}
                    </div>

                    <label className="local-field max-w-xs">
                      <span>{t("language")}</span>
                      <select
                        aria-label={t("language")}
                        value={language}
                        onChange={(event) =>
                          setLanguage(event.target.value as AppLanguage)
                        }
                      >
                        <option value="en">English</option>
                        <option value="ar">العربية</option>
                      </select>
                    </label>
                  </div>
                )}

                {requested === "profile" && <AccountPanel section="profile" />}

                {requested === "security" && (
                  <div className="space-y-4">
                    <p className="rounded-xl border border-blue-200 bg-[#EFF6FF] p-3.5 text-[12.5px] text-[#1E3A8A]">
                      {tr(
                        "Use your enrolled authenticator or a saved recovery code when prompted. Do not share setup keys or recovery codes. Session lifetime is enforced by the server; inactive sessions expire automatically.",
                        "استخدم تطبيق المصادقة المسجل أو رمز استرداد محفوظ عند الطلب. لا تشارك مفاتيح الإعداد أو رموز الاسترداد. يحدد الخادم مدة الجلسة وتنتهي الجلسات غير النشطة تلقائياً.",
                      )}
                    </p>
                    <SecurityPanel />
                  </div>
                )}

                {requested === "notifications" && (
                  <AccountPanel section="notifications" />
                )}

                {requested === "company" &&
                  hasPermission(user, "company:settings") && (
                    <CompanySettings />
                  )}

                {requested === "legal" && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <Link
                      to="/privacy"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-4 rounded-xl border border-[#EAECF0] hover:border-[#1D63ED] hover:bg-[#EFF6FF]/40 flex items-center justify-between gap-3"
                    >
                      <div className="flex items-center gap-3">
                        <TonedIcon name="shield" tone="blue" />
                        <strong className="text-[13.5px] font-semibold text-[#101828]">
                          {t("privacy")}
                        </strong>
                      </div>
                      <V22Icon
                        name="chevron-right"
                        size={16}
                        className="text-[#667085] rtl:rotate-180"
                      />
                    </Link>

                    <Link
                      to="/terms"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-4 rounded-xl border border-[#EAECF0] hover:border-[#1D63ED] hover:bg-[#EFF6FF]/40 flex items-center justify-between gap-3"
                    >
                      <div className="flex items-center gap-3">
                        <TonedIcon name="file" tone="slate" />
                        <strong className="text-[13.5px] font-semibold text-[#101828]">
                          {t("terms")}
                        </strong>
                      </div>
                      <V22Icon
                        name="chevron-right"
                        size={16}
                        className="text-[#667085] rtl:rotate-180"
                      />
                    </Link>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      </div>
    </AriesWorkspace>
  );
}
