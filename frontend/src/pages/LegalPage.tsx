import { Link } from "react-router-dom";
import AriesAuth from "../components/layout/AriesAuth";
import { useLanguage } from "../context/LanguageContext";
import { V22Icon } from "../components/ui/V22Icons";

type Props = { kind: "privacy" | "terms" };

export default function LegalPage({ kind }: Props) {
  const privacy = kind === "privacy";
  const { language, t } = useLanguage();

  const sections =
    language === "ar"
      ? privacy
        ? [
            [
              "المعلومات والمستندات",
              "يعالج DocFlow AI بيانات الحساب ومستندات الأعمال التي يرفعها المستخدمون المصرح لهم لتوفير استخراج البيانات والتحقق والمراجعة وإدارة سير العمل.",
            ],
            [
              "الوصول والأمان",
              "يجب على المستخدمين حماية بيانات تسجيل الدخول، واستخدام المصادقة متعددة العوامل عند توفرها، وعدم رفع إلا المستندات المصرح لهم بمعالجتها. ويخضع الوصول إلى معلومات الشركة للصلاحيات التي يطبقها النظام.",
            ],
            [
              "الاحتفاظ بالبيانات والطلبات",
              "تخضع إجراءات الاحتفاظ والحذف والاستضافة وطلبات أصحاب البيانات لسياسات مشغل الخدمة والاتفاقيات المعمول بها. تواصل مع مسؤول مساحة العمل للاستفسار عن بيانات مؤسستك.",
            ],
          ]
        : [
            [
              "الاستخدام المصرح به",
              "استخدم مساحة العمل لأغراض الأعمال المشروعة فقط، ولا ترسل إلا المستندات والمعلومات التي تملك صلاحية تقديمها.",
            ],
            [
              "مسؤولية الحساب",
              "أنت مسؤول عن الحفاظ على سرية بيانات تسجيل الدخول وإبلاغ مسؤول مساحة العمل فور الاشتباه في وصول غير مصرح به.",
            ],
            [
              "المراجعة والموافقات",
              "نتائج الاستخراج والتحقق الآلي أدوات مساعدة لاتخاذ القرار. ويظل الموظفون المخولون مسؤولين عن مراجعة المعلومات واعتماد المعاملات التجارية.",
            ],
          ]
      : privacy
        ? [
            [
              "Information and documents",
              "DocFlow AI processes account details and business documents submitted by authorized users to provide document extraction, validation, review and workflow features.",
            ],
            [
              "Access and security",
              "Users should protect their credentials, use available multi-factor authentication and only upload documents they are authorized to process. Access to company information is governed by the permissions enforced by the service.",
            ],
            [
              "Retention and requests",
              "Retention, deletion, hosting and data-subject request procedures are governed by the service operator's published policies and applicable agreements. Contact your workspace administrator for questions about your organization's data.",
            ],
          ]
        : [
            [
              "Authorized use",
              "Use the workspace only for lawful business purposes and only with documents and information you are authorized to submit.",
            ],
            [
              "Account responsibility",
              "You are responsible for maintaining the confidentiality of your sign-in credentials and promptly reporting suspected unauthorized access to your workspace administrator.",
            ],
            [
              "Review and approvals",
              "Automated extraction and validation results are decision-support outputs. Authorized personnel remain responsible for reviewing information and approving business transactions.",
            ],
          ];

  return (
    <AriesAuth kind="register" wide>
      <div className="space-y-4">
        <div>
          <h1 className="text-[25px] font-bold tracking-tight text-[#0F172A]">
            {privacy ? t("privacy") : t("terms")}
          </h1>
          <p className="mt-1 text-[13.5px] text-[#64748B]">
            {language === "ar"
              ? privacy
                ? "كيفية التعامل مع المعلومات عند استخدام DocFlow AI."
                : "الشروط الأساسية لاستخدام مساحة عمل DocFlow AI."
              : privacy
                ? "How information is handled when using DocFlow AI."
                : "The basic terms for using the DocFlow AI workspace."}
          </p>
        </div>

        <div className="space-y-3">
          {sections.map(([heading, copy]) => (
            <section
              key={heading}
              className="p-4 rounded-2xl bg-[#F8FAFC] border border-[#E2E8F0]"
            >
              <h2 className="text-[14px] font-bold text-[#0F172A]">
                {heading}
              </h2>
              <p className="mt-1.5 text-[13px] text-[#475569] leading-relaxed">
                {copy}
              </p>
            </section>
          ))}
        </div>

        <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] text-[12px] text-[#475569] leading-relaxed">
          {language === "ar"
            ? "للاستفسار عن اتفاقيات المؤسسات أو سياسات الاحتفاظ بالبيانات أو متطلبات الأمان المعتمدة، تواصل مع مسؤول مساحة العمل لديك."
            : "For organization-specific service agreements, data retention schedules, or security governance inquiries, contact your workspace administrator."}
        </div>

        <div className="pt-1 flex flex-wrap items-center gap-2.5">
          <Link
            to="/"
            className="h-10 px-4 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#334155] inline-flex items-center gap-2 transition"
          >
            <V22Icon
              name="chevron-left"
              size={15}
              className="rtl:rotate-180"
            />
            <span>
              {language === "ar" ? "العودة إلى الصفحة الرئيسية" : "Back to home"}
            </span>
          </Link>
          <Link
            to="/register"
            className="h-10 px-4 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#334155] inline-flex items-center gap-2 transition"
          >
            <span>{t("backRegister")}</span>
          </Link>
        </div>
      </div>
    </AriesAuth>
  );
}
