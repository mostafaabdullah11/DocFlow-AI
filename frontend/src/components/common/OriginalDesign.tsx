import { Link } from "react-router-dom";
import editorialDocumentsImg from "../../assets/landing-documents-editorial.webp";
import { useLanguage } from "../../context/LanguageContext";
import { V22Icon } from "../ui";

export function AuthShowcase() {
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  return (
    <aside className="hidden lg:flex lg:w-[48%] bg-[#F4F7FC] flex-col justify-between p-10 xl:p-14 border-s border-[#E2E8F0]">
      <div className="flex items-center justify-end">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline"
        >
          <span>{tr("Product overview", "نظرة عامة على المنصة")}</span>
          <V22Icon
            name="chevron-right"
            size={14}
            className="rtl:rotate-180"
          />
        </Link>
      </div>

      <div className="my-8 max-w-[480px] mx-auto w-full space-y-6">
        <div className="overflow-hidden rounded-3xl border border-[#E2E8F0] bg-white shadow-sm">
          <img
            src={editorialDocumentsImg}
            alt={tr(
              "Organized financial documents on a modern desk",
              "مستندات مالية منظمة على مكتب حديث",
            )}
            className="w-full aspect-[4/3] object-cover block"
          />
        </div>

        <div className="space-y-2.5">
          <h2 className="text-[22px] font-bold tracking-tight text-[#0F172A] leading-snug">
            {tr(
              "Financial documents, organized with confidence.",
              "مستنداتك المالية، منظّمة بثقة ووضوح.",
            )}
          </h2>
          <p className="text-[14px] text-[var(--df-muted)] leading-relaxed">
            {tr(
              "Review invoices and purchase orders, verify extracted totals, manage team approvals, and export clean records from your company workspace.",
              "راجع الفواتير وأوامر الشراء، وتحقق من الإجماليات المستخرجة، وأدر اعتمادات الفريق، وصدّر سجلات جاهزة من مساحة عمل شركتك.",
            )}
          </p>
        </div>
      </div>

      <div className="max-w-[480px] mx-auto w-full pt-4 border-t border-[#E2E8F0] flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[var(--df-muted)]">
        <span>
          {tr("Isolated company workspaces", "مساحات عمل معزولة لكل شركة")}
        </span>
        <span>
          {tr("Two-factor authentication", "مصادقة ثنائية لحماية الحساب")}
        </span>
      </div>
    </aside>
  );
}

export const OriginalShowcase = AuthShowcase;
