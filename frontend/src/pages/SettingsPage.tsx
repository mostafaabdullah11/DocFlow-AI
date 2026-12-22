import { Link, useSearchParams } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import Icon from "../components/common/Icon";
import type { IconName } from "../components/common/Icon";
import { useAuth } from "../context/AuthContext";
import { ThemeControl } from "../context/ThemeContext";
import { isLiveWorkspace } from "../services/workspaceService";
import { AccountPanel, CompanySettings } from "./LiveAccountPanel";
import SecurityPanel from "./SecurityPanel";
import { useLanguage } from "../context/LanguageContext";
import type { AppLanguage } from "../context/LanguageContext";
import { hasPermission } from "../types/auth";

export default function SettingsPage() {
  const { user } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const [params, setParams] = useSearchParams();
  const tr = (en: string, ar: string) => language === "ar" ? ar : en;
  const available: { id:string; label:string; icon:IconName }[] = [
    {id:"appearance",label:t("appearance"),icon:"settings"},
    {id:"language",label:t("language"),icon:"globe"},
    {id:"profile",label:tr("Profile & password","الملف الشخصي وكلمة المرور"),icon:"user"},
    {id:"security",label:tr("Security & sessions","الأمان والجلسات"),icon:"shield"},
    {id:"notifications",label:tr("Notifications","الإشعارات"),icon:"mail"},
    ...(hasPermission(user,"company:settings") ? [{id:"company",label:tr("Company policies","سياسات الشركة"),icon:"building" as const}] : []),
    {id:"legal",label:tr("Legal information","المعلومات القانونية"),icon:"file"}
  ];
  const requested = params.get("section") || "appearance";
  const section = available.find(item=>item.id===requested);
  const requiresLive = ["profile","security","notifications","company"].includes(requested);
  return <AriesWorkspace active="settings" title={t("settings")} description={t("manageAccount")}>
    <div className="df-settings-page">
      <section className="df-settings-intro">
        <div><h2>{t("settings")}</h2><p>{t("profileAppearance")}</p></div>
        <div className="df-settings-identity">
          <span className="df-settings-avatar">{(user?.full_name || "U").trim().slice(0,1).toUpperCase()}</span>
          <span><strong><bdi>{user?.full_name}</bdi></strong><small><bdi>{user?.email}</bdi></small></span>
        </div>
      </section>
      <div className="df-settings-layout">
        <nav className="df-settings-nav" aria-label={t("settings")}>
          {available.map(item=><button key={item.id} type="button"
            aria-current={requested===item.id ? "page":undefined}
            onClick={()=>setParams({section:item.id})}>
            <Icon name={item.icon} size={18}/>{item.label}
          </button>)}
        </nav>
        <section className="df-settings-card" aria-label={section?.label || t("settings")}>
          {!section ? <div role="alert">{tr("This settings section is unavailable for your role.","هذا القسم من الإعدادات غير متاح لصلاحيتك.")}</div>
          : requiresLive && !isLiveWorkspace ? <div className="df-settings-notice" role="status">{t("liveOnly")}</div>
          : <>
            <div className="df-settings-card-heading"><span className="df-settings-icon"><Icon name={section.icon} size={19}/></span><h3>{section.label}</h3></div>
            {requested==="appearance" && <><p>{t("chooseTheme")}</p><ThemeControl/></>}
            {requested==="language" && <><p>{t("languageDescription")}</p><label className="df-language-control"><span>{t("language")}</span><select aria-label={t("language")} value={language} onChange={event=>setLanguage(event.target.value as AppLanguage)}><option value="en">English</option><option value="ar">العربية</option></select></label></>}
            {requested==="profile" && <AccountPanel section="profile"/>}
            {requested==="security" && <>
              <p className="df-settings-notice">{tr("Use your enrolled authenticator or a saved recovery code when prompted. Do not share setup keys or recovery codes. Session lifetime is enforced by the server; inactive sessions expire automatically.","استخدم تطبيق المصادقة المسجل أو رمز استرداد محفوظ عند الطلب. لا تشارك مفاتيح الإعداد أو رموز الاسترداد. يحدد الخادم مدة الجلسة وتنتهي الجلسات غير النشطة تلقائياً.")}</p>
              <SecurityPanel/>
            </>}
            {requested==="notifications" && <AccountPanel section="notifications"/>}
            {requested==="company" && hasPermission(user,"company:settings") && <CompanySettings/>}
            {requested==="legal" && <div className="df-role-actions"><Link to="/privacy" target="_blank" rel="noopener noreferrer">{t("privacy")}</Link><Link to="/terms" target="_blank" rel="noopener noreferrer">{t("terms")}</Link></div>}
          </>}
        </section>
      </div>
    </div>
  </AriesWorkspace>;
}
