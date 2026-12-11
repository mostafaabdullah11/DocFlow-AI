# DB-02 — إصلاح اختبار Audit Concurrency وRollback

الحزمة دي **Hotfix صغير فقط**؛ انسخ فولدر `database` لجذر المشروع واختر Replace
للملفات المتطابقة. لا تحذف `database` القديم ولا تستبدل فولدر المشروع كله.

الملفات:
- `database/migrations/137_audit_concurrent_chain.sql`: يخصص ID النهائي للسجل بعد قفل الشركة؛ يحافظ على ملفات Migrations القديمة وبياناتها.
- `database/scripts/db02_acceptance_review.py`: يختبر كتابة متزامنة بحساب `docflow_app`، ويفصل اختبار Rollback الكامل في قاعدة فارغة مستقلة.
- `database/docs/audit-design.md`: شرح السبب والحل وحدود الرجوع على بيانات حقيقية.

شغّل (بدون Docker):

```powershell
powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_acceptance.ps1
```

**المهم:** الـRollback لنسخة أقدم من 128 مع وجود مستندات من الأنواع الجديدة
بيتم رفضه عمدًا علشان ميضيّعش بيانات. هيظهر WARN محتاج خطة Data Export/
Migration مش FAIL، في حين إن المراجعة هتعمل up/down/up لكل 44 Migration
على قاعدة اختبار جديدة وفاضية.

لا تعتبر الـWARN الخاصة بـPostgreSQL 16 أو تكامل Backend/CI نجاح نهائي.
متعملش Commit/Push قبل نتيجة التقرير الجديدة ومراجعة الصلاحيات.
