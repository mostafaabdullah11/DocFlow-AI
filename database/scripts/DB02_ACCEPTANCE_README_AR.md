# مراجعة DB-02 الشاملة — تشغيل مرة واحدة

> الفحص المحلي **مش** شهادة جاهزية إنتاج؛ بيختبر قاعدة مؤقتة مستقلة على PostgreSQL الموجود على Windows، من غير Docker أو Commit أو Push.

1. انسخ ملفي `db02_acceptance_review.py` و`run_db02_acceptance.ps1` إلى `database/scripts` في المشروع، بدون حذف الملفات القديمة.
2. افتح PowerShell في جذر `DocFlow-AI-team`، وتأكّد إنك على `feature/db-02-core-schema`.
3. شغّل:

```powershell
powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_acceptance.ps1
```

يتحقق السكربت من مسار اتصال `docflow_ai_test` المحلي فقط، ثم يعمل قاعدة بيانات مؤقتة عشوائية للاختبارات ويزيلها في النهاية. قاعدة الاختبار الأصلية لا تُكتب عليها بيانات، **لكن Migration 110 تتعامل مع PostgreSQL roles وهي موارد مشتركة عبر قواعد نفس الـPostgreSQL cluster**؛ شغّله فقط على PostgreSQL المحلي المخصص للتطوير، وليس خادمًا مشتركًا أو إنتاجيًا.

## الاختبارات المجمعة

- فحص Migrations من 001 إلى 136 وصياغة Python والـDemo.
- تطبيق كل Migrations على قاعدة فارغة، ثم تشغيل اختبارات `database/tests` الحالية.
- مسح كل جداول الشركات والتأكد من RLS ENABLE/FORCE والسياسات والـViews وGrants.
- استعمال `docflow_app` فعليًا للتأكد من عدم ظهور بيانات بدون tenant context ومنع INSERT لشركة أخرى.
- إنشاء 1,000 Audit event، ثم تزوير صف في القاعدة المؤقتة والتأكد من اكتشافه.
- اختبار إضافة Audit متزامنة من عاملين، ثم حجز Job واحد من عاملين دون تكرار.
- **تنفيذ** SQL الـDemo المولدة لـ400 فاتورة و120 PO وحساب D11/D12 مع Credit Note.
- إدخال 10,000 Document تجريبي وتشغيل `EXPLAIN (ANALYZE, BUFFERS)` تحت `docflow_app`، مع فحص حدود 100/200 ms محليًا.
- Rollback لجميع الـMigrations ثم Re-apply وإعادة اختبارات `database/tests`.

## النتائج

يُحفظ تقرير Markdown وJSON في `%TEMP%\DocFlow_DB02_Reviews`، ويطبع مكانهما في Terminal. علامة **FAIL** تعني مشكلة تحتاج تعديلًا؛ **WARN** تعني شرط قبول/تكامل لم يُستوفَ. قد يفشل فحص جديد رغم نجاح الـ85 اختبار السابقة؛ الهدف كشف الثغرات لا إخفاؤها.

لم يُنفّذ أي اختبار PostgreSQL محلي في بيئة تجهيز الحزمة، والنتائج يجب الحصول عليها من جهازك. اختبارات PostgreSQL 16 في CI، تكامل Backend/AI، مراجعة M5/M6، النسخ الاحتياطية، ومزودي البريد/ETA الحقيقيين خارج نطاق هذا السكربت.
