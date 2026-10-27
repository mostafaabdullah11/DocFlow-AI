# رفع DocFlow AI على GitHub وإنشاء الـ Branches — Windows PowerShell / VS Code

## 1) جهّز الملفات

1. فك ضغط ملف ZIP.
2. افتح مجلد **docflow-ai** نفسه في VS Code (File > Open Folder).
3. افتح Terminal > New Terminal وتأكد أن المسار ينتهي بـ `docflow-ai`.
4. تأكد من تثبيت Git عبر `git --version`.

## 2) اعمل GitHub Repository فاضي

1. GitHub > New repository.
2. الاسم المقترح: `docflow-ai`.
3. اختار Private أو Public حسب قرار الفريق.
4. **لا تختار** Add README أو .gitignore أو License لأن الملفات موجودة محليًا.
5. Create repository.
6. انسخ رابط HTTPS اللي شكله `https://github.com/USERNAME/docflow-ai.git`.

## 3) ارفع الـ main لأول مرة

نفّذ الأوامر دي بالترتيب، داخل مجلد المشروع:

```powershell
git init -b main
git add .
git commit -m "chore: initialize DocFlow AI project structure"
git remote add origin https://github.com/YOUR_USERNAME/docflow-ai.git
git push -u origin main
```

**مهم:** بدّل `YOUR_USERNAME` باسم حسابك أو اسم الـ GitHub Organization. لو Git طلب منك تحدد الاسم والإيميل:

```powershell
git config --global user.name "YOUR NAME"
git config --global user.email "YOUR_EMAIL@example.com"
```

وبعدها أعد أمر `git commit` ثم كمل.

## 4) أنشئ development

```powershell
git switch -c development
git push -u origin development
```

بكده عندك فرعين موجودين على GitHub: `main` و`development`.

**مقترح:** خلي `development` الفرع الافتراضي للـ PRs لتقليل احتمال دمج Features على `main` بالغلط. `main` للنسخ المستقرة.

## 5) ضيف أعضاء الفريق واحمِ الفروع

1. من إعدادات المستودع، ضيف أعضاء الفريق بـ Collaborators أو Team access.
2. من Settings > Rules > Rulesets (أو Branch protection حسب واجهة GitHub):
   - افرض Pull Request قبل الدمج على `main` و`development`.
   - Reviewer approval واحدة على الأقل.
   - منع التعديل المباشر على الفروع المحمية.
   - فعّل required CI status checks **بعد** ما M5 يجهز GitHub Actions وتظهر أسماء الـ Checks.
3. راجع صلاحيات الإدارة وباقي الاستثناءات حتى لا يكون في إمكانية bypass غير مقصودة.

ملحوظة: إتاحة بعض قواعد الحماية قد تختلف حسب نوع المستودع والخطة والصلاحيات.

## 6) كل Member يعمل Branch من development

كل عضو يعمل Clone من GitHub على جهازه:

```powershell
git clone https://github.com/YOUR_USERNAME/docflow-ai.git
cd docflow-ai
git fetch origin
git switch development
git pull origin development
```

كل عضو **يختار** اسم الـ Branch الخاص به، مثال عضو الـ Database:

```powershell
git switch -c feature/m1-database-schema
```

أسماء الـ Branches المقترحة:

- M1: `feature/m1-database-schema`
- M2: `feature/m2-ai-ocr-pipeline`
- M3: `feature/m3-backend-foundation`
- M4: `feature/m4-frontend-foundation`
- M5: `feature/m5-devops-infrastructure`
- M6: `feature/m6-qa-test-plan`

لما العضو يخلص جزء قابل للتسليم:

```powershell
git add .
git commit -m "feat(m1): add initial database migrations"
git push -u origin feature/m1-database-schema
```

**بدّل** اسم الـ Branch ورسالة الـ Commit حسب العضو والتاسك.

افتح Pull Request على GitHub، واختر:

- **base:** `development`
- **compare:** `feature/m1-database-schema` (أو اسم Branch العضو)

راجع الـ PR، شغّل CI، وبعد الموافقة اعمل Merge.

## 7) لو هتعمل Feature تانية

```powershell
git switch development
git pull origin development
git switch -c feature/NEW-TASK-NAME
```

متعملش Branch جديدة من Branch قديمة عليها تغييرات غير مدموجة إلا لو ده متفق عليه صراحة؛ الأصل إن كل Branch مستقلة تبدأ من أحدث `development`.

## 8) لما توصلوا لنسخة مستقرة

اعملوا PR من `development` إلى `main`، بعد الـ Review ونجاح الاختبارات. بعدها المسؤول عن الـ Release يقدر يعمل Tag، مثال:

```powershell
git switch main
git pull origin main
git tag v0.1
git push origin v0.1
```

ده مثال للنسخة الأولى بعد **الدمج الفعلي**، مش دلوقتي لمجرد إنشاء مجلدات.
