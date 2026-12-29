import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { Link } from "react-router-dom";
import heroEditorialImg from "../assets/landing-hero-editorial.webp";
import documentsEditorialImg from "../assets/landing-documents-editorial.webp";
import Brand from "../components/common/Brand";
import { useLanguage } from "../context/LanguageContext";
import { V22ThemeQuickToggle } from "../context/ThemeContext";
import { TonedIcon, V22Accordion, V22Icon } from "../components/ui";
import type { V22IconName, V22Tone } from "../components/ui";

type TeamRoleKey = "owners" | "managers" | "reviewers";

const ROLE_KEYS: readonly TeamRoleKey[] = ["owners", "managers", "reviewers"];

const CAPABILITIES: readonly {
  id: string;
  icon: V22IconName;
  tone: V22Tone;
  enTitle: string;
  arTitle: string;
  enDesc: string;
  arDesc: string;
}[] = [
  {
    id: "capture",
    icon: "file",
    tone: "blue",
    enTitle: "Invoice & Purchase Order Capture",
    arTitle: "قراءة الفواتير وأوامر الشراء",
    enDesc:
      "Read supplier names, dates, currencies, tax amounts, and line items from digital PDFs and scanned images.",
    arDesc:
      "استخلص أسماء الموردين والتواريخ والعملات والضرائب وجداول البنود من ملفات PDF والصور الممسوحة ضوئياً.",
  },
  {
    id: "checks",
    icon: "validation",
    tone: "green",
    enTitle: "Arithmetic & Duplicate Checks",
    arTitle: "فحص الحسابات واكتشاف التكرار",
    enDesc:
      "Spot subtotal or tax discrepancies automatically and flag invoices that match existing supplier records.",
    arDesc:
      "اكتشف فروقات المجاميع والضرائب تلقائياً، ونبّه الفريق عند تطابق فاتورة جديدة مع سجل سابق لنفس المورد.",
  },
  {
    id: "matching",
    icon: "po-matching",
    tone: "cyan",
    enTitle: "Purchase Order Matching",
    arTitle: "مطابقة أوامر الشراء",
    enDesc:
      "Compare incoming supplier invoices against open purchase orders to review quantity and price differences.",
    arDesc:
      "قارن فواتير الموردين الواردة بأوامر الشراء المفتوحة لمراجعة فروقات الكميات والأسعار بوضوح.",
  },
  {
    id: "review",
    icon: "review",
    tone: "purple",
    enTitle: "Side-by-Side Document Review",
    arTitle: "مراجعة المستند جنباً إلى جنب",
    enDesc:
      "Inspect the original document right beside editable fields, add team notes, and keep a clear revision trail.",
    arDesc:
      "افحص المستند الأصلي بجانب الحقول القابلة للتعديل، وأضف ملاحظات الفريق مع حفظ سجل واضح للتعديلات.",
  },
  {
    id: "approvals",
    icon: "approval-queue",
    tone: "amber",
    enTitle: "Role-Based Team Approvals",
    arTitle: "اعتمادات الفريق حسب الصلاحيات",
    enDesc:
      "Route reviewed documents to Owners, Administrators, or Managers with configurable approval thresholds.",
    arDesc:
      "وجّه المستندات المراجَعة إلى المالك أو المسؤول أو المدير المالي وفق حدود صلاحيات الاعتماد المحددة.",
  },
  {
    id: "exports",
    icon: "export",
    tone: "slate",
    enTitle: "Accounting Exports & Analytics",
    arTitle: "التصدير المحاسبي والتقارير",
    enDesc:
      "Filter approved company records by supplier, document type, or date range and export clean Excel or CSV files.",
    arDesc:
      "صفِّ السجلات المعتمدة حسب المورد أو النوع أو الفترة الزمنية وحمّل ملفات Excel أو CSV جاهزة للمحاسبة.",
  },
];

const WORKFLOW_STEPS: readonly {
  icon: V22IconName;
  enTitle: string;
  arTitle: string;
  enDesc: string;
  arDesc: string;
}[] = [
  {
    icon: "upload",
    enTitle: "Upload invoices or purchase orders",
    arTitle: "ارفع الفواتير أو أوامر الشراء",
    enDesc:
      "Drop in PDF, JPG, or PNG files—or select incoming attachments from an authorized read-only company mailbox.",
    arDesc:
      "ارفع ملفات PDF أو JPG أو PNG بسهولة، أو اختر المرفقات الواردة من بريد الشركة المرتبط للقراءة فقط.",
  },
  {
    icon: "review",
    enTitle: "Verify extracted details",
    arTitle: "تحقق من البيانات المستخرجة",
    enDesc:
      "Review the document beside structured totals and line items, and resolve any validation or duplicate warnings.",
    arDesc:
      "راجع المستند بجانب الإجماليات والبنود المستخرجة، وعالج أي ملاحظات تتعلق بالحسابات أو التكرار.",
  },
  {
    icon: "approval-queue",
    enTitle: "Approve with clear accountability",
    arTitle: "اعتمد بمسؤولية واضحة",
    enDesc:
      "Authorized approvers sign off within their assigned limits, recording comments and decision history automatically.",
    arDesc:
      "يعتمد المسؤولون المستندات ضمن حدود صلاحياتهم مع توثيق الملاحظات وسجل القرارات تلقائياً.",
  },
  {
    icon: "export",
    enTitle: "Export clean, approved records",
    arTitle: "صدّر السجلات المعتمدة",
    enDesc:
      "Download multi-sheet Excel workbooks or flat CSV files ready for your accounting system and audit archive.",
    arDesc:
      "حمّل ملفات Excel متعددة الأوراق أو ملفات CSV جاهزة لأنظمة المحاسبة والأرشفة.",
  },
];

const TEAM_ROLES: Record<
  TeamRoleKey,
  {
    enTab: string;
    arTab: string;
    enHeading: string;
    arHeading: string;
    enSummary: string;
    arSummary: string;
    enPoints: readonly [string, string, string];
    arPoints: readonly [string, string, string];
  }
> = {
  owners: {
    enTab: "Company Owners & Admins",
    arTab: "المالكون والمسؤولون",
    enHeading: "Full visibility over company policies, team access, and audit history.",
    arHeading: "رؤية شاملة لسياسات الشركة وصلاحيات الفريق وسجل النشاط.",
    enSummary:
      "Set up your company workspace, invite team members with the right role, configure approval policies, and oversee financial operations.",
    arSummary:
      "أنشئ مساحة عمل شركتك، وادعُ أعضاء الفريق بالأدوار المناسبة، واضبط سياسات الاعتماد وتابع العمليات المالية.",
    enPoints: [
      "Manage Owner, Administrator, Manager, and Employee accounts",
      "Configure separation-of-duties and two-factor authentication policies",
      "Inspect company-wide activity logs and export approved financial records",
    ],
    arPoints: [
      "إدارة حسابات المالك والمسؤول والمدير والموظف داخل الشركة",
      "ضبط سياسات فصل المهام والمصادقة الثنائية لحماية الحسابات",
      "مراجعة سجل النشاط الكامل وتصدير السجلات المالية المعتمدة",
    ],
  },
  managers: {
    enTab: "Finance Managers",
    arTab: "المديرون الماليون",
    enHeading: "Focused approval queues, purchase-order oversight, and spend reports.",
    arHeading: "قوائم اعتماد واضحة، ومتابعة لأوامر الشراء وتقارير الإنفاق.",
    enSummary:
      "Review flagged documents, compare invoices against purchase orders, approve within assigned financial limits, and monitor supplier balances.",
    arSummary:
      "راجع المستندات التي تتطلب انتباهاً، وقارن الفواتير بأوامر الشراء، واعتمد ضمن الحدود المالية المخصصة لك.",
    enPoints: [
      "Approve or return reviewed documents within assigned monetary limits",
      "Track purchase-order remaining balances separated cleanly by currency",
      "Export approved invoices and purchase orders for accounting sign-off",
    ],
    arPoints: [
      "اعتماد المستندات المراجَعة أو إعادتها بملاحظات ضمن سقف الصلاحية المحدد",
      "متابعة الأرصدة المتبقية لأوامر الشراء مفصولة بدقة حسب العملة",
      "تصدير الفواتير وأوامر الشراء المعتمدة للمراجعة المحاسبية",
    ],
  },
  reviewers: {
    enTab: "Operations & Reviewers",
    arTab: "فريق العمليات والمراجعة",
    enHeading: "A calm daily workspace for uploading and verifying documents.",
    arHeading: "مساحة عمل يومية هادئة لرفع المستندات وتدقيق بياناتها.",
    enSummary:
      "Upload incoming supplier documents, check extracted fields side-by-side against the original pages, and prepare clean records for approval.",
    arSummary:
      "ارفع مستندات الموردين الواردة، ودقق الحقول المستخرجة بجانب الصفحات الأصلية، وجهّز سجلات دقيقة للاعتماد.",
    enPoints: [
      "Drag-and-drop PDF or scanned image uploads with instant status tracking",
      "Edit header fields and line items beside zoomed document previews",
      "Collaborate with finance managers through document comments",
    ],
    arPoints: [
      "رفع ملفات PDF والصور بالسحب والإفلات مع متابعة فورية لحالة المعالجة",
      "تعديل حقول الترويسة والبنود بجانب معاينة واضحة لصفحات المستند",
      "التعاون مع المديرين الماليين عبر التعليقات الموثقة على كل مستند",
    ],
  },
};

const SECURITY_ITEMS: readonly {
  icon: V22IconName;
  tone: V22Tone;
  enTitle: string;
  arTitle: string;
  enDesc: string;
  arDesc: string;
}[] = [
  {
    icon: "shield",
    tone: "blue",
    enTitle: "Two-Factor Authentication",
    arTitle: "المصادقة الثنائية (MFA)",
    enDesc:
      "Protect team sign-ins with Google Authenticator verification codes, manual setup keys, and single-use recovery codes.",
    arDesc:
      "احمِ تسجيل دخول الفريق برموز Google Authenticator ومفاتيح الإعداد اليدوية ورموز الاسترداد لمرة واحدة.",
  },
  {
    icon: "team",
    tone: "purple",
    enTitle: "Role-Based Access Control",
    arTitle: "صلاحيات دقيقة حسب الدور",
    enDesc:
      "Permissions for uploading, reviewing, approving, exporting, and managing users are enforced by the server for every role.",
    arDesc:
      "تُطبَّق صلاحيات الرفع والمراجعة والاعتماد والتصدير وإدارة المستخدمين من الخادم لكل دور وظيفي.",
  },
  {
    icon: "building",
    tone: "cyan",
    enTitle: "Isolated Company Workspaces",
    arTitle: "عزل كامل لبيانات كل شركة",
    enDesc:
      "Documents, suppliers, comments, approvals, notifications, and exports remain strictly scoped to your company account.",
    arDesc:
      "تبقى المستندات والموردون والتعليقات والاعتمادات والإشعارات وعمليات التصدير معزولة بالكامل داخل حساب شركتك.",
  },
  {
    icon: "lock",
    tone: "green",
    enTitle: "Active Session Control",
    arTitle: "التحكم في الجلسات النشطة",
    enDesc:
      "View active signed-in devices, revoke individual sessions immediately, and issue one-time temporary passwords for new staff.",
    arDesc:
      "اعرض الأجهزة النشطة، وأنهِ أي جلسة فوراً عند الحاجة، وأصدر كلمات مرور مؤقتة لمرة واحدة للموظفين الجدد.",
  },
];

const FAQS: readonly {
  enQ: string;
  arQ: string;
  enA: string;
  arA: string;
}[] = [
  {
    enQ: "Which document types and file formats can we upload?",
    arQ: "ما أنواع المستندات وصيغ الملفات التي يمكننا رفعها؟",
    enA: "DocFlow AI supports Invoices and Purchase Orders uploaded as PDF, JPG, JPEG, or PNG files (up to 10 MB and up to 10 PDF pages per file).",
    arA: "يدعم DocFlow AI الفواتير وأوامر الشراء بصيغ PDF وJPG وJPEG وPNG (بحد أقصى 10 ميجابايت وحتى 10 صفحات لملفات PDF).",
  },
  {
    enQ: "Can our team review and edit extracted fields before approval?",
    arQ: "هل يمكن لفريقنا مراجعة الحقول المستخرجة وتعديلها قبل الاعتماد؟",
    enA: "Yes. Reviewers inspect the original document pages side-by-side with extracted fields and line items, save verified corrections, and re-run validation checks before submitting for approval.",
    arA: "نعم. يفحص المراجعون صفحات المستند الأصلي بجانب الحقول والبنود المستخرجة، ويحفظون التعديلات الصحيحة ويعيدون فحص التحقق قبل الاعتماد.",
  },
  {
    enQ: "How do roles and approval limits work across a company?",
    arQ: "كيف تعمل الأدوار وحدود الاعتماد داخل الشركة؟",
    enA: "Each company workspace includes four roles: Company Owner, Company Administrator, Manager (with configurable monetary approval limits), and Employee, plus optional separation-of-duties policies.",
    arA: "تضم كل شركة أربعة أدوار: مالك الشركة، ومسؤول الشركة، والمدير (بحد اعتماد مالي قابل للتخصيص)، والموظف، مع إمكانية تفعيل سياسة فصل المهام.",
  },
  {
    enQ: "How does two-factor authentication work for team members?",
    arQ: "كيف تعمل المصادقة الثنائية لأعضاء الفريق؟",
    enA: "Team members scan an account-specific QR code with Google Authenticator (or enter a setup key) and confirm a 6-digit code. Single-use recovery codes are provided during setup.",
    arA: "يمسح عضو الفريق رمز QR الخاص بحسابه عبر تطبيق Google Authenticator (أو يدخل مفتاح الإعداد) ويؤكد الرمز المكوّن من 6 أرقام، مع استلام رموز استرداد لمرة واحدة.",
  },
  {
    enQ: "Which records are included when exporting to Excel or CSV?",
    arQ: "ما السجلات التي يشملها التصدير إلى Excel أو CSV؟",
    enA: "Only approved documents belonging to your company workspace are exported. You can filter exports by document type, supplier name, and document date range.",
    arA: "تقتصر ملفات التصدير على المستندات المعتمدة التابعة لشركتك فقط، مع إمكانية التصفية حسب نوع المستند واسم المورد ونطاق التاريخ.",
  },
];

export default function LandingPage() {
  const { language, setLanguage } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [roleTab, setRoleTab] = useState<TeamRoleKey>("owners");
  const menuButton = useRef<HTMLButtonElement>(null);
  const roleButtons = useRef<Partial<Record<TeamRoleKey, HTMLButtonElement>>>({});

  function handleRoleKeys(event: ReactKeyboardEvent<HTMLButtonElement>, index: number) {
    const direction = language === "ar" ? -1 : 1;
    let next: number;
    switch (event.key) {
      case "Home": next = 0; break;
      case "End": next = ROLE_KEYS.length - 1; break;
      case "ArrowRight": next = index + direction; break;
      case "ArrowLeft": next = index - direction; break;
      default: return;
    }
    event.preventDefault();
    const role = ROLE_KEYS[(next + ROLE_KEYS.length) % ROLE_KEYS.length];
    setRoleTab(role);
    roleButtons.current[role]?.focus();
  }

  useEffect(() => {
    document.title =
      language === "ar"
        ? "DocFlow AI — إدارة المستندات المالية بوضوح وثقة"
        : "DocFlow AI — Financial Documents, Handled with Clarity";
  }, [language]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
        menuButton.current?.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [mobileMenuOpen]);

  const navLinks = [
    { href: "#features", label: tr("Features", "المميزات") },
    { href: "#how-it-works", label: tr("How it works", "كيف يعمل") },
    { href: "#security", label: tr("Security", "الأمان") },
    { href: "#faqs", label: tr("FAQs", "الأسئلة الشائعة") },
  ];

  const activeRole = TEAM_ROLES[roleTab];

  return (
    <div className="min-h-screen w-full bg-[var(--df-canvas)] text-[var(--df-text)] overflow-x-clip">
      {/* A. CLEAN PUBLIC HEADER */}
      <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-[#EAECF0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-[72px] flex items-center justify-between gap-3">
          <Brand to="/" />

          <nav
            aria-label={tr("Public navigation", "التنقل الرئيسي")}
            className="hidden min-[1100px]:flex items-center gap-5 xl:gap-8"
          >
            {navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="text-[14px] font-medium text-[#475467] hover:text-[#0F172A] whitespace-nowrap transition"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            <V22ThemeQuickToggle />

            <button
              type="button"
              onClick={() => setLanguage(language === "ar" ? "en" : "ar")}
              aria-label={
                language === "ar" ? "Switch to English" : "التبديل إلى العربية"
              }
              className="h-9 px-2.5 sm:px-3 rounded-xl border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] text-[12.5px] font-semibold text-[#475467] inline-flex items-center gap-1.5 whitespace-nowrap transition"
            >
              <V22Icon name="globe" size={15} className="hidden min-[410px]:block text-[#667085]" />
              <span>{language === "ar" ? "English" : "العربية"}</span>
            </button>

            <div className="hidden sm:flex items-center gap-2.5">
              <Link
                to="/login"
                className="h-9 px-3.5 rounded-xl text-[13.5px] font-semibold text-[#344054] hover:text-[#0F172A] hover:bg-[#F2F4F7] inline-flex items-center justify-center whitespace-nowrap transition"
              >
                {tr("Sign In", "تسجيل الدخول")}
              </Link>

              <Link
                to="/register"
                className="h-9 px-4 rounded-full bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13.5px] font-semibold shadow-xs inline-flex items-center justify-center whitespace-nowrap transition"
              >
                {tr("Create Company", "إنشاء شركة")}
              </Link>
            </div>

            <button
              ref={menuButton}
              type="button"
              aria-label={
                mobileMenuOpen
                  ? tr("Close menu", "إغلاق القائمة")
                  : tr("Open menu", "فتح القائمة")
              }
              aria-expanded={mobileMenuOpen}
              aria-controls="landing-mobile-menu"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              className="min-[1100px]:hidden w-9 h-9 rounded-xl border border-[#EAECF0] bg-white text-[#344054] inline-flex items-center justify-center shrink-0"
            >
              <V22Icon name={mobileMenuOpen ? "close" : "menu"} size={18} />
            </button>
          </div>
        </div>

        <div
          id="landing-mobile-menu"
          hidden={!mobileMenuOpen}
          className="min-[1100px]:hidden border-t border-[#EAECF0] bg-white px-4 py-4 space-y-3 shadow-lg"
        >
            <nav
              aria-label={tr("Mobile navigation", "قائمة الجوال")}
              className="grid gap-1"
            >
              {navLinks.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="min-h-[42px] px-3.5 py-2.5 rounded-xl text-[14px] font-semibold text-[#344054] hover:bg-[#F8FAFC] hover:text-[#1D63ED] flex items-center"
                >
                  {item.label}
                </a>
              ))}
            </nav>

            <div className="pt-2.5 border-t border-[#F2F4F7] flex items-center justify-end gap-2.5 sm:hidden">
              <Link
                to="/login"
                onClick={() => setMobileMenuOpen(false)}
                className="df-btn !min-h-[42px] flex-1"
              >
                {tr("Sign In", "تسجيل الدخول")}
              </Link>
              <Link
                to="/register"
                onClick={() => setMobileMenuOpen(false)}
                className="df-btn df-btn--primary !min-h-[42px] flex-1"
              >
                {tr("Create Company", "إنشاء شركة")}
              </Link>
            </div>
        </div>
      </header>

      <main>
        {/* B. WELCOMING EDITORIAL HERO */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6 sm:pt-9 pb-6 sm:pb-10">
          <div className="df-landing-hero rounded-[28px] p-5 sm:p-9 xl:p-12">
            <div className="grid gap-7 md:grid-cols-[1fr_0.95fr] lg:gap-10 xl:gap-14 items-center">
              <div className="min-w-0 space-y-5 lg:space-y-6">
                <h1 className="text-[clamp(1.9rem,4.25vw,3.35rem)] font-extrabold tracking-tight rtl:tracking-normal text-[#0F172A] leading-[1.09] rtl:leading-[1.4]">
                  {tr("Financial documents,", "مستنداتك المالية،")}
                  <span className="block text-[#1D63ED] mt-1.5">
                    {tr("handled with clarity.", "بوضوح وتنظيم متكامل.")}
                  </span>
                </h1>

                <p className="text-[15px] lg:text-[17px] text-[#475467] leading-relaxed max-w-[52ch]">
                  {tr(
                    "Review invoices and purchase orders, resolve discrepancies, and export approved records from one workspace.",
                    "راجع الفواتير وأوامر الشراء، وعالج الفروقات، وصدّر السجلات المعتمدة من مساحة عمل واحدة.",
                  )}
                </p>

                <div className="flex flex-wrap items-center gap-2.5 pt-1">
                  <Link
                    to="/register"
                    className="h-12 px-4 lg:px-6 rounded-full bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[14px] font-semibold shadow-sm hover:shadow-md inline-flex items-center justify-center gap-2 transition-all"
                  >
                    <span>{tr("Create Company", "إنشاء شركة")}</span>
                    <V22Icon
                      name="chevron-right"
                      size={16}
                      className="rtl:rotate-180"
                    />
                  </Link>

                  <Link
                    to="/login"
                    className="h-12 px-4 lg:px-6 rounded-full bg-white hover:bg-[#F8FAFC] border border-[#CBD5E1] text-[#0F172A] text-[14px] font-semibold inline-flex items-center justify-center transition-all"
                  >
                    {tr("Sign In", "تسجيل الدخول")}
                  </Link>
                </div>
              </div>

              <figure className="min-w-0 overflow-hidden rounded-[22px] border border-[var(--df-border)] shadow-cardHover">
                <img
                  src={heroEditorialImg}
                  alt={tr(
                    "Finance professional reviewing documents at a sunlit desk",
                    "مسؤول مالي يراجع المستندات على مكتب مضاء بضوء طبيعي",
                  )}
                  fetchPriority="high"
                  className="block w-full aspect-[4/3] md:aspect-square lg:aspect-[5/4] object-cover object-[center_38%]"
                />
              </figure>
            </div>
          </div>
        </section>

        {/* C. CAPABILITIES */}
        <section
          id="features"
          className="scroll-mt-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-14 sm:pt-8 sm:pb-20"
        >
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-11">
            <h2 className="text-[28px] sm:text-[35px] font-extrabold tracking-tight text-[#0F172A] leading-tight">
              {tr(
                "Everything your finance team needs",
                "كل ما يحتاجه فريقك المالي في مكان واحد",
              )}
            </h2>
            <p className="text-[15px] text-[#64748B] max-w-md leading-relaxed">
              {tr(
                "Thoughtful tools for capturing, checking, approving, and exporting business documents without clutter.",
                "أدوات مدروسة لقراءة مستندات الأعمال والتحقق منها واعتمادها وتصديرها دون تعقيد.",
              )}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-8 border-t border-[var(--df-border)]">
            {CAPABILITIES.map((item) => (
              <article
                key={item.id}
                className="flex items-start gap-4 border-b border-[var(--df-border)] py-5 sm:py-6"
              >
                <TonedIcon
                  name={item.icon}
                  tone={item.tone}
                  className="!w-10 !h-10 !rounded-xl"
                />
                <div className="min-w-0">
                  <h3 className="text-[16px] font-bold text-[#0F172A]">
                    {tr(item.enTitle, item.arTitle)}
                  </h3>
                  <p className="mt-1 text-[14px] text-[#475467] leading-relaxed">
                    {tr(item.enDesc, item.arDesc)}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* D. HOW IT WORKS (EDITORIAL SPLIT) */}
        <section
          id="how-it-works"
          className="scroll-mt-20 bg-white border-y border-[#EAECF0] py-16 sm:py-22"
        >
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-14 items-center">
            <div className="lg:col-span-6 space-y-8">
              <div className="space-y-2.5">
                <h2 className="text-[28px] sm:text-[35px] font-extrabold tracking-tight text-[#0F172A] leading-tight">
                  {tr(
                    "From incoming file to approved record",
                    "من استلام الملف إلى السجل المحاسبي المعتمد",
                  )}
                </h2>
                <p className="text-[15px] text-[#64748B] leading-relaxed">
                  {tr(
                    "Automation handles the repetitive reading and arithmetic checks while your team stays in control of every decision.",
                    "يتولى النظام القراءة وفحص الحسابات المتكررة، بينما يحتفظ فريقك بالقرار النهائي في كل خطوة.",
                  )}
                </p>
              </div>

              <ol role="list" className="space-y-5">
                {WORKFLOW_STEPS.map((step) => (
                  <li key={step.icon} className="flex items-start gap-4">
                    <TonedIcon name={step.icon} tone="blue" />
                    <div className="pt-0.5 space-y-1">
                      <h3 className="text-[16px] font-bold text-[#0F172A]">
                        {tr(step.enTitle, step.arTitle)}
                      </h3>
                      <p className="text-[14px] text-[#475467] leading-relaxed">
                        {tr(step.enDesc, step.arDesc)}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>

            </div>

            <div className="lg:col-span-6">
              <figure className="rounded-[28px] border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 shadow-[0_20px_44px_-16px_rgba(15,23,42,0.09)] max-w-lg mx-auto lg:max-w-none">
                <div className="overflow-hidden rounded-[22px]">
                  <img
                    src={documentsEditorialImg}
                    loading="lazy"
                    decoding="async"
                    alt={tr(
                      "Structured paper documents and folders on a stone desk",
                      "ملفات ومستندات ورقية منظمة على سطح مكتبي هادئ",
                    )}
                    className="w-full aspect-[5/4] lg:aspect-[11/10] object-cover object-center block"
                  />
                </div>
              </figure>
            </div>
          </div>
        </section>

        {/* E. TEAM ROLES WORKSPACE BAND */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 sm:py-20">
          <div className="df-midnight-showcase rounded-[28px] p-7 sm:p-11 lg:p-14 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <div className="lg:col-span-6 space-y-6">
              <h2 className="df-midnight-title text-[28px] sm:text-[34px] font-extrabold tracking-tight leading-tight">
                {tr(
                  "One workspace, tailored to every role.",
                  "مساحة عمل واحدة، مصممة لكل دور في فريقك.",
                )}
              </h2>

              <div
                role="tablist"
                aria-label={tr("Company workspace roles", "أدوار مساحة العمل")}
                className="flex flex-wrap gap-2"
              >
                {ROLE_KEYS.map((key, index) => {
                  const item = TEAM_ROLES[key];
                  const active = roleTab === key;
                  return (
                    <button
                      key={key}
                      ref={(button) => { if (button) roleButtons.current[key] = button; }}
                      id={`landing-role-${key}`}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      aria-controls="landing-role-details"
                      tabIndex={active ? 0 : -1}
                      onClick={() => setRoleTab(key)}
                      onKeyDown={(event) => handleRoleKeys(event, index)}
                      className={`px-4 py-2 rounded-full text-[13px] font-semibold transition ${
                        active
                          ? "bg-[#2563EB] text-white"
                          : "bg-white/10 text-slate-300 hover:bg-white/15 hover:text-white"
                      }`}
                    >
                      {tr(item.enTab, item.arTab)}
                    </button>
                  );
                })}
              </div>

            </div>

            <div className="lg:col-span-6" id="landing-role-details" role="tabpanel" aria-labelledby={`landing-role-${roleTab}`} tabIndex={0}>
              <div className="card-crisp rounded-2xl p-6 sm:p-8 space-y-5">
                <h3 className="text-[17px] font-bold text-[#0F172A] leading-snug">
                  {tr(activeRole.enHeading, activeRole.arHeading)}
                </h3>
                <p className="text-[14px] leading-relaxed text-[#475467]">
                  {tr(activeRole.enSummary, activeRole.arSummary)}
                </p>

                <ul className="space-y-3.5">
                  {(language === "ar"
                    ? activeRole.arPoints
                    : activeRole.enPoints
                  ).map((point) => (
                    <li
                      key={point}
                      className="flex items-start gap-3 text-[14px] text-[#344054] leading-relaxed"
                    >
                      <V22Icon
                        name="check-circle"
                        size={18}
                        className="text-[#1D63ED] shrink-0 mt-0.5"
                      />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* F. SECURITY & GOVERNANCE */}
        <section
          id="security"
          className="scroll-mt-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 sm:py-16"
        >
          <div className="max-w-2xl mb-10 space-y-2">
            <h2 className="text-[28px] sm:text-[34px] font-extrabold tracking-tight text-[#0F172A]">
              {tr(
                "Security built into daily work",
                "أمان مدمج في تفاصيل العمل اليومي",
              )}
            </h2>
            <p className="text-[14.5px] text-[#64748B] leading-relaxed">
              {tr(
                "Practical safeguards that protect company credentials, financial records, and approval authority.",
                "ضوابط عملية تحمي حسابات الشركة وسجلاتها المالية وصلاحيات الاعتماد.",
              )}
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {SECURITY_ITEMS.map((item) => (
              <article
                key={item.enTitle}
                className="card-crisp p-6 sm:p-7 rounded-2xl flex items-start gap-4 hover:-translate-y-0.5 hover:shadow-cardHover transition-all duration-200"
              >
                <TonedIcon
                  name={item.icon}
                  tone={item.tone}
                  className="!w-11 !h-11 !rounded-2xl shrink-0"
                />
                <div className="space-y-1.5">
                  <h3 className="text-[16px] font-bold text-[#0F172A]">
                    {tr(item.enTitle, item.arTitle)}
                  </h3>
                  <p className="text-[13.5px] text-[#475467] leading-relaxed">
                    {tr(item.enDesc, item.arDesc)}
                  </p>
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* G. COMMON QUESTIONS (MINIMAL HAIRLINE SPLIT) */}
        <section
          id="faqs"
          className="scroll-mt-20 bg-white border-t border-[#EAECF0] py-16 sm:py-22"
        >
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
            <div className="lg:col-span-4 space-y-2.5">
              <h2 className="text-[28px] sm:text-[34px] font-extrabold tracking-tight text-[#0F172A]">
                {tr("Common questions", "الأسئلة الشائعة")}
              </h2>
              <p className="text-[14.5px] text-[#64748B] leading-relaxed">
                {tr(
                  "Clear answers on how documents, reviews, roles, and exports work in DocFlow AI.",
                  "إجابات واضحة حول كيفية إدارة المستندات والمراجعة والصلاحيات والتصدير.",
                )}
              </p>
            </div>

            <div className="lg:col-span-8 border-t border-[#EAECF0]">
              {FAQS.map((faq, idx) => (
                <V22Accordion
                  key={faq.enQ}
                  variant="faq"
                  defaultOpen={idx === 0}
                  title={tr(faq.enQ, faq.arQ)}
                >
                  <p className="text-[14px] text-[#475467] leading-relaxed">
                    {tr(faq.enA, faq.arA)}
                  </p>
                </V22Accordion>
              ))}
            </div>
          </div>
        </section>

        {/* H. CLOSING CALL TO ACTION */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-18">
          <div className="df-landing-hero rounded-[28px] px-6 py-12 sm:px-12 sm:py-16 text-center">
            <div className="max-w-2xl mx-auto space-y-5">
              <h2 className="text-[28px] sm:text-[36px] font-extrabold tracking-tight text-[#0F172A] leading-tight">
                {tr(
                  "Bring clarity to your company's financial documents.",
                  "امنح مستندات شركتك المالية الوضوح والتنظيم الذي تستحقه.",
                )}
              </h2>
              <p className="text-[15.5px] text-[#475467] leading-relaxed">
                {tr(
                  "Create a dedicated workspace for your team in minutes, or sign in to continue your reviews.",
                  "أنشئ مساحة عمل مخصصة لفريقك خلال دقائق، أو سجّل الدخول لمتابعة أعمالك.",
                )}
              </p>
              <div className="flex flex-wrap items-center justify-center gap-3.5 pt-2">
                <Link
                  to="/register"
                  className="h-12 px-7 rounded-full bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[15px] font-semibold shadow-sm hover:shadow-md inline-flex items-center justify-center gap-2 transition-all"
                >
                  <span>{tr("Create Company", "إنشاء شركة")}</span>
                  <V22Icon
                    name="chevron-right"
                    size={16}
                    className="rtl:rotate-180"
                  />
                </Link>
                <Link
                  to="/login"
                  className="h-12 px-7 rounded-full bg-white hover:bg-[#F8FAFC] border border-[#CBD5E1] text-[#0F172A] text-[15px] font-semibold inline-flex items-center justify-center transition-all"
                >
                  {tr("Sign In", "تسجيل الدخول")}
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* I. EDITORIAL FOOTER */}
      <footer className="bg-white border-t border-[#EAECF0] py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div className="space-y-2 max-w-sm">
              <Brand to="/" />
              <p className="text-[13px] text-[#64748B] leading-relaxed">
                {tr(
                  "Structured financial document review, team approvals, and accounting exports for modern companies.",
                  "مراجعة منظمة للمستندات المالية، واعتمادات الفريق، والتصدير المحاسبي للشركات الحديثة.",
                )}
              </p>
            </div>

            <nav
              aria-label={tr("Footer navigation", "روابط التذييل")}
              className="flex flex-wrap items-center gap-x-6 gap-y-2.5 text-[13.5px] font-medium text-[#475467]"
            >
              {navLinks.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  className="hover:text-[#0F172A] transition"
                >
                  {item.label}
                </a>
              ))}
              <Link to="/login" className="hover:text-[#0F172A] transition">
                {tr("Sign In", "تسجيل الدخول")}
              </Link>
              <Link to="/register" className="hover:text-[#0F172A] transition">
                {tr("Create Company", "إنشاء شركة")}
              </Link>
              <Link to="/privacy" className="hover:text-[#0F172A] transition">
                {tr("Privacy Policy", "سياسة الخصوصية")}
              </Link>
              <Link to="/terms" className="hover:text-[#0F172A] transition">
                {tr("Terms of Service", "شروط الخدمة")}
              </Link>
            </nav>
          </div>

          <div className="pt-6 border-t border-[#F2F4F7] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-[12.5px] text-[#64748B]">
            <span>
              © {new Date().getFullYear()} DocFlow AI.{" "}
              {tr("All rights reserved.", "جميع الحقوق محفوظة.")}
            </span>
            <span>
              {tr(
                "Financial document review, approvals & accounting exports.",
                "مراجعة المستندات المالية والاعتمادات والتصدير المحاسبي.",
              )}
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
