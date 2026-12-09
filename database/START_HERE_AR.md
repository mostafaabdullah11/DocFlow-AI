# ابدأ من هنا — نسخة Database الكاملة

**دي حزمة فولدر `database` بالكامل، مبنية على ZIP اللي اترفع يوم 9 ديسمبر 2026.**
اتحافظ على الـMigrations والـTests القديمة `001–102` بدون تغيير.
اتضاف 23 Migration جديدة، واختبارات وأمثلة مالية وملفات Demo وPerformance.

**مهم:** الأكواد الجديدة لسه محتاجة تشغيل فعلي على PostgreSQL؛ اللي اتعمل هنا
هو فحص الملفات وبايثون وتوليد بيانات Demo فقط. ما تعملش Push أو Merge قبل الاختبارات.

## الاستبدال

1. افتح `C:\Users\amedm\Downloads\DocFlow-AI-team`.
2. اتأكد إنك على `feature/db-02-core-schema`، واعمل نسخة احتياطية من فولدر
   `database` القديم أو احتفظ بنسخة الـGit commit الحالي.
3. فك ZIP وانقل فولدر `database` إلى داخل المشروع، واختار **Replace** للملفات
   المطابقة. ما تعملش `database/database` بالغلط.
4. ما تلمسش `.env` ولا فولدرات `backend` أو `frontend` أو `docs` الموجودة.
5. من PowerShell في جذر المشروع شغّل:

```powershell
powershell -ExecutionPolicy Bypass -File database/scripts/run_db02_windows.ps1
```

السكربت بيقرأ اتصال PostgreSQL **الاختباري المحلي فقط** وبيعمل Database
مؤقتة باسم عشوائي، يطبّق كل الـMigrations، يشغّل كل اختبارات الـDB،
يرجع كل الـMigrations ويطبقهم مرة تانية ويعيد الاختبارات.
ما بيستخدمش Docker ومش بيحذف قاعدة `docflow_ai_test` الأساسية.

**لو ظهر أي خطأ، ما تعملش Commit.** ابعتلي الـError فقط بدون URL أو Password
عشان نصلّحه. بعد ما ينجح نعمل Review ونقسم Commits ونفتح PR إلى `dev`.

الملفات `database/docs/known-gaps-and-gates.md` و`migration-guide-v2.md`
بتوضح إيه المكتمل كودياً وإيه لسه محتاج موافقة الفريق واختبار PostgreSQL 16.
