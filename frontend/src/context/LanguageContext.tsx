import arabicUi from "../i18n/ar.json";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type AppLanguage = "en" | "ar";
const STORAGE_KEY = "docflow.language.v1";

type Dictionary = Record<string, string>;
const dictionaries: Record<AppLanguage, Dictionary> = {
  en: {
    navOverview: "Overview", navDocuments: "Documents", navBusiness: "Business operations", navAdministration: "Administration", poMatching: "PO Matching",
    settings: "Settings", dashboard: "Dashboard", myDashboard: "My Dashboard",
    upload: "Upload Documents", documentLibrary: "Document Library", myDocuments: "My Documents",
    review: "AI Review Workspace", validation: "Validation Center", duplicates: "Duplicate Detection",
    analytics: "Analytics & Reports", financial: "Financial Operations", business: "Business Workspace",
    export: "Export Center", email: "Email Inbox", team: "Team Management", signOut: "Sign Out",
    search: "Search documents, invoices, suppliers...", uploadDocument: "Upload Document",
    manageAccount: "Manage your account, workspace preferences and security.",
    workspacePreferences: "WORKSPACE PREFERENCES", makeWork: "Make DocFlow work your way",
    profileAppearance: "Review your profile, appearance and account security from one place.",
    appearance: "Appearance", chooseTheme: "Choose the display theme for this browser and account.",
    language: "Language", languageDescription: "Choose the language used across the application.",
    english: "English", arabic: "العربية", accountSecurity: "Account, company and security",
    existingSecurity: "These controls use the existing account and security APIs.",
    accountAndSecurity: "Account and security", liveOnly: "Security settings are available when connected to the live backend.",
    platformOwner: "Platform Owner Console", platformUnavailable: "Platform-wide administration is not enabled for this account.",
    companyOwner: "Company Owner", ownerScope: "Manage your company workspace, team and business operations.",
    privacy: "Privacy Policy", terms: "Terms of Service", acceptPolicies: "I have read and agree to the Privacy Policy and Terms of Service.",
    policyNotPersisted: "Your selection is required to continue registration. The current registration API does not store a consent record.",
    backRegister: "Back to registration", legal: "LEGAL", allRights: "All rights reserved.",
  },
  ar: {
    navOverview: "نظرة عامة", navDocuments: "المستندات", navBusiness: "العمليات التجارية", navAdministration: "الإدارة", poMatching: "مطابقة أوامر الشراء",
    settings: "الإعدادات", dashboard: "لوحة التحكم", myDashboard: "لوحتي",
    upload: "رفع المستندات", documentLibrary: "مكتبة المستندات", myDocuments: "مستنداتي",
    review: "مراجعة المستندات الذكية", validation: "مركز التحقق", duplicates: "اكتشاف التكرار",
    analytics: "التحليلات والتقارير", financial: "العمليات المالية", business: "مساحة العمل التجارية",
    export: "مركز التصدير", email: "البريد الوارد", team: "إدارة الفريق", signOut: "تسجيل الخروج",
    search: "ابحث في المستندات والفواتير والموردين...", uploadDocument: "رفع مستند",
    manageAccount: "إدارة الحساب وتفضيلات مساحة العمل والأمان.",
    workspacePreferences: "تفضيلات مساحة العمل", makeWork: "اجعل DocFlow مناسباً لطريقة عملك",
    profileAppearance: "راجع ملفك الشخصي والمظهر وأمان الحساب من مكان واحد.",
    appearance: "المظهر", chooseTheme: "اختر المظهر لهذه المتصفح والحساب.",
    language: "اللغة", languageDescription: "اختر اللغة المستخدمة في التطبيق.",
    english: "English", arabic: "العربية", accountSecurity: "الحساب والشركة والأمان",
    existingSecurity: "تستخدم هذه الإعدادات واجهات الحساب والأمان الحالية.",
    accountAndSecurity: "الحساب والأمان", liveOnly: "إعدادات الأمان متاحة عند الاتصال بالخادم الفعلي.",
    platformOwner: "لوحة مالك المنصة", platformUnavailable: "إدارة المنصة بالكامل غير مفعلة لهذا الحساب.",
    companyOwner: "مالك الشركة", ownerScope: "إدارة مساحة عمل شركتك والفريق والعمليات التجارية.",
    privacy: "سياسة الخصوصية", terms: "شروط الخدمة", acceptPolicies: "قرأت وأوافق على سياسة الخصوصية وشروط الخدمة.",
    policyNotPersisted: "اختيار الموافقة مطلوب لمتابعة التسجيل. واجهة التسجيل الحالية لا تحفظ سجل الموافقة في قاعدة البيانات.",
    backRegister: "العودة إلى التسجيل", legal: "الشؤون القانونية", allRights: "جميع الحقوق محفوظة.",
  },
};

interface LanguageContextValue {
  language: AppLanguage;
  setLanguage: (language: AppLanguage) => void;
  t: (key: string) => string;
}
const LanguageContext = createContext<LanguageContextValue | null>(null);
function readLanguage(): AppLanguage {
  try { return localStorage.getItem(STORAGE_KEY) === "ar" ? "ar" : "en"; }
  catch { return "en"; }
}
export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<AppLanguage>(readLanguage);
  const setLanguage = (next: AppLanguage) => {
    setLanguageState(next);
    try { localStorage.setItem(STORAGE_KEY, next); } catch { /* browser storage may be unavailable */ }
  };
  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);
  const value = useMemo(() => ({ language, setLanguage, t: (key: string) => dictionaries[language][key] ?? dictionaries.en[key] ?? key }), [language]);
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}
export function useLanguage() {
  const context = useContext(LanguageContext);
  return context ?? { language: "en" as const, setLanguage: () => undefined, t: (key: string) => dictionaries.en[key] ?? key };
}

/** Only localize known UI copy. Never translate document data, IDs or API values. */
export function translateUiText(value: string, language: AppLanguage): string {
  if (language !== "ar") return value;
  const trimmed = value.trim().replace(/\s+/g, " ");
  const translated = (arabicUi as Record<string, string>)[trimmed];
  return translated === undefined ? value : value.replace(/^\s*[\s\S]*?\s*$/, () =>
    (value.match(/^\s*/)?.[0] ?? "") + translated + (value.match(/\s*$/)?.[0] ?? ""));
}
export function useUiText() {
  const { language } = useLanguage();
  return (value: string) => translateUiText(value, language);
}
