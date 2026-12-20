import { Link } from "react-router-dom";
import AriesAuth from "../components/layout/AriesAuth";
import { useLanguage } from "../context/LanguageContext";

type Props = { kind: "privacy" | "terms" };

export default function LegalPage({ kind }: Props) {
  const privacy = kind === "privacy";
  const { language, t } = useLanguage();
  return (
    <AriesAuth kind="register">
      <div className="df-legal-page">
        <span className="df-settings-eyebrow">DOCFLOW AI · {t("legal")}</span>
        <h1 className="aries-auth-title">{privacy ? t("privacy") : t("terms")}</h1>
        <p className="aries-auth-description">{language === "ar" ? (privacy ? "كيفية التعامل مع المعلومات عند استخدام DocFlow AI." : "الشروط الأساسية لاستخدام مساحة عمل DocFlow AI.") : (privacy ? "How information is handled when using DocFlow AI." : "The basic terms for using the DocFlow AI workspace.")}</p>
        {language === "ar" ? (privacy ? (
          <>
            <h2>المعلومات والمستندات</h2>
            <p>يعالج DocFlow AI بيانات الحساب ومستندات الأعمال التي يرفعها المستخدمون المصرح لهم لتوفير استخراج البيانات والتحقق والمراجعة وإدارة سير العمل.</p>
            <h2>الوصول والأمان</h2>
            <p>يجب على المستخدمين حماية بيانات تسجيل الدخول، واستخدام المصادقة متعددة العوامل عند توفرها، وعدم رفع إلا المستندات المصرح لهم بمعالجتها. ويخضع الوصول إلى معلومات الشركة للصلاحيات التي يطبقها النظام.</p>
            <h2>الاحتفاظ بالبيانات والطلبات</h2>
            <p>تخضع إجراءات الاحتفاظ والحذف والاستضافة وطلبات أصحاب البيانات لسياسات مشغل الخدمة والاتفاقيات المعمول بها. تواصل مع مسؤول مساحة العمل للاستفسار عن بيانات مؤسستك.</p>
          </>
        ) : (
          <>
            <h2>الاستخدام المصرح به</h2>
            <p>استخدم مساحة العمل لأغراض الأعمال المشروعة فقط، ولا ترسل إلا المستندات والمعلومات التي تملك صلاحية تقديمها.</p>
            <h2>مسؤولية الحساب</h2>
            <p>أنت مسؤول عن الحفاظ على سرية بيانات تسجيل الدخول وإبلاغ مسؤول مساحة العمل فور الاشتباه في وصول غير مصرح به.</p>
            <h2>المراجعة والموافقات</h2>
            <p>نتائج الاستخراج والتحقق الآلي أدوات مساعدة لاتخاذ القرار. ويظل الموظفون المخولون مسؤولين عن مراجعة المعلومات واعتماد المعاملات التجارية.</p>
          </>
        )) : (privacy ? (
          <>
            <h2>Information and documents</h2>
            <p>DocFlow AI processes account details and business documents submitted by authorized users to provide document extraction, validation, review and workflow features.</p>
            <h2>Access and security</h2>
            <p>Users should protect their credentials, use available multi-factor authentication and only upload documents they are authorized to process. Access to company information is governed by the permissions enforced by the service.</p>
            <h2>Retention and requests</h2>
            <p>Retention, deletion, hosting and data-subject request procedures are governed by the service operator's published policies and applicable agreements. Contact your workspace administrator for questions about your organization's data.</p>
          </>
        ) : (
          <>
            <h2>Authorized use</h2>
            <p>Use the workspace only for lawful business purposes and only with documents and information you are authorized to submit.</p>
            <h2>Account responsibility</h2>
            <p>You are responsible for maintaining the confidentiality of your sign-in credentials and promptly reporting suspected unauthorized access to your workspace administrator.</p>
            <h2>Review and approvals</h2>
            <p>Automated extraction and validation results are decision-support outputs. Authorized personnel remain responsible for reviewing information and approving business transactions.</p>
          </>
        ))}
        <p className="df-legal-disclaimer">{language === "ar" ? "هذه صفحات معلومات أولية للمنتج وليست بديلاً عن المراجعة القانونية أو النص النهائي المعتمد من المؤسسة." : "These frontend information pages are a product UI baseline, not a substitute for legal review or the organization's final approved policy text."}</p>
        <Link to="/register" className="aries-btn aries-btn--outline">{t("backRegister")}</Link>
      </div>
    </AriesAuth>
  );
}
