# فني حاسوب ذكي — خطة البنية التحتية والتشغيل (Infrastructure Plan)

**الإصدار:** 1.0 (MVP)  
**الوثائق المرجعية المعتمدة:**
- `Cahier_charge.md` (الإصدار 1.1 — القرارات التقنية، الأمان، الاعتمادية، الأداء، حدود MVP)
- `new files/architecture.md` (الإصدار 1.0)
- `new files/api-contract.md` (الإصدار 1.0)
- `new files/backend-plan.md` (الإصدار 1.0)
- `new files/frontend-plan.md` (الإصدار 1.0)

تحدد هذه الوثيقة حوكمة البنية التحتية والتشغيل والبيئات والشبكات والأسرار والنسخ الاحتياطي والمراقبة لمكونات مشروع **فني حاسوب ذكي** الأربعة، دون إضافة خدمات غير مطلوبة في الإصدار الأول.

---

## فهرس المحتويات

1. الغرض والمبادئ التشغيلية
2. المكونات والخدمات المطلوبة (وما استُبعد في MVP)
3. طوبولوجيا الشبكة والمنافذ والنطاقات (Networking, Ports & Domains)
4. استراتيجية قاعدة البيانات والتخزين (Supabase + PostgreSQL & Local SQLite)
5. المهام الخلفية والطوابير والخدمات الخارجية (Background Jobs & OpenAI API)
6. تغليف ونشر برنامج Windows 11 Agent
7. إدارة البيئات ومتغيرات البيئة والأسرار (Environments & Secrets)
8. استراتيجية النشر وخطوط التحقق (Deployment & CI/CD)
9. المراقبة والسجلات والتنبيهات التشغيلية (Monitoring & Logging)
10. الأمان والنسخ الاحتياطي والتعافي وقابلية التوسع
11. الافتراضات والأسئلة المفتوحة

---

## 1. الغرض والمبادئ التشغيلية

تهدف خطة البنية التحتية إلى ضمان تشغيل عملي موثوق وقابل للتجربة على حاسوب **Windows 11** حقيقي (`Cahier_charge.md` القسم 2.1)، مع الالتزام بالمبادئ التالية:
- **البساطة المتناسبة مع MVP:** استخدام المكونات المعتمدة في `Cahier_charge.md` فقط (`React + Vite + PWA`، `FastAPI`، `Supabase + PostgreSQL`، `OpenAI API`، `Python Agent` على Windows 11).
- **الاتصال المركزي المشفر:** جميع الاتصالات خارج `localhost` تعمل عبر **HTTPS/TLS** إلزامياً (`7.1`).
- **الاتصال الصادر فقط من Agent:** لا تُفتح أي منافذ واردة على حاسوب المستخدم؛ يبادر Agent بالاتصال الصادر نحو Backend (`architecture.md` `A-01`).
- **حالة عديمة الجلسة للـ Backend (Stateless API):** لا يُخزَّن أي ملف مستخدم أو حالة دائمة على نظام ملفات خادم FastAPI؛ تُحفظ البيانات الدائمة في Supabase PostgreSQL، وبيانات الانقطاع في SQLite داخل Agent.

---

## 2. المكونات والخدمات المطلوبة (وما استُبعد في MVP)

### 2.1 جدول المكونات المعتمدة

| المكوّن | التقنية / الدور | بيئة التشغيل | المنفذ المحلي |
|---|---|---|---|
| **Frontend (`frontend`)** | تطبيق ويب موحد `React + Vite + PWA` | متصفح الحاسوب والهاتف (ملفات ثابتة عبر CDN في الإنتاج) | `:5173` |
| **Backend (`backend`)** | خادم `FastAPI` (Python / Uvicorn) + المجدول الداخلي | حاوية/خدمة تطبيقات Python (Linux) | `:8000` |
| **Database & Auth (`supabase`)** | `Supabase + PostgreSQL` (Auth + الجداول + سياسات RLS) | خدمة Supabase المُدارة | مشروع Supabase محلي/تطويري |
| **External AI (`openai`)** | `OpenAI API` لتفسير النتائج وصياغة الردود | سحابة OpenAI (عبر `backend` حصراً) | — (HTTPS صادر) |
| **Companion Agent (`agent`)** | `Python Agent` + مخزن محلي `SQLite` | حاسوب المستخدم على **Windows 11** فقط | لا يفتح منافذ واردة |

### 2.2 الخدمات المستبعدة عمداً في MVP (عدم إضافتها دون مسوغ)
- **لا توجد قاعدة NoSQL (مثل MongoDB):** الاعتماد الحصري على Supabase PostgreSQL (`Cahier_charge.md` القسم 4).
- **لا يوجد خادم Redis أو وسطاء رسائل (مثل RabbitMQ/Kafka):** وفق `backend-plan.md` القسم 8، تكفي فهارس PostgreSQL وجدول `sync_queue` وحالات `diagnostic_tasks` في MVP.
- **لا يوجد خادم WebSocket مستقل (مثل Socket.IO):** يعتمد MVP على REST API وHTTPS Polling الموثق في `api-contract.md`.
- **لا يوجد تخزين ملفات مستخدمين (Object Storage للملفات الشخصية):** يحظر `Cahier_charge.md` القسم 7.4 رفع ملفات المستخدم إلى الخادم في MVP؛ لذا لا يُنشأ Bucket لملفات المستخدمين.
- **لا يوجد خادم إشعارات دفعية خارجي (مثل FCM):** يعتمد MVP على جدول `notifications` داخل التطبيق (مع إبقاء قنوات الدفع الإضافية كسؤال مفتوح).

---

## 3. طوبولوجيا الشبكة والمنافذ والنطاقات (Networking, Ports & Domains)

### 3.1 الطوبولوجيا المحلية (Local Development)

```text
[Browser / PWA]       ──HTTP──►  http://localhost:5173  (Vite Dev Server)
[Browser / Frontend]  ──HTTP──►  http://localhost:8000/v1 (FastAPI)
[Windows 11 Agent]    ──HTTP──►  http://localhost:8000/v1 (FastAPI — في التطوير المحلي)
[FastAPI Backend]     ──HTTPS─►  Supabase (Auth + PostgreSQL)
[FastAPI Backend]     ──HTTPS─►  https://api.openai.com/v1
```

### 3.2 الطوبولوجيا في Staging و Production (HTTPS/TLS إلزامي)

```text
[PC / Mobile PWA]     ──HTTPS─►  https://<app-domain> (Static CDN)
[PC / Mobile PWA]     ──HTTPS─►  https://api.<domain>/v1 (FastAPI behind TLS)
[Windows 11 Agent]    ──HTTPS─►  https://api.<domain>/v1 (Outbound TLS only)
[FastAPI Backend]     ──TLS───►  Supabase Managed PostgreSQL + Auth
[FastAPI Backend]     ──HTTPS─►  OpenAI API (Server Key only)
```

### 3.3 قواعد الشبكة والنطاقات
- **إلزامية HTTPS لتطبيق PWA:** لا يعمل `Service Worker` وتثبيت PWA في المتصفحات (خصوصاً على الهاتف) خارج `localhost` إلا عبر **HTTPS** صالح.
- **فصل بيئة Staging:** نطاق فرعي منفصل (`staging.<domain>` و`api.staging.<domain>`) مع مشروع Supabase منفصل تماماً عن الإنتاج.
- **سياسة CORS:** تقييد `CORS_ALLOWED_ORIGINS` بنطاقات تطبيق الويب المعتمدة فقط؛ ولا يحتاج Python Agent إلى CORS لأنه عميل غير متصفح.
- **جدار الحماية على Windows 11:** اتصال Agent صادر فقط (`HTTPS:443`)؛ لا يُطلب من المستخدم فتح أي منفذ وارد على جهاز التوجيه أو جدار حماية Windows.

---

## 4. استراتيجية قاعدة البيانات والتخزين (Supabase + PostgreSQL & Local SQLite)

### 4.1 بيئات Supabase + PostgreSQL

| البيئة | الإعداد | العزل والأمان |
|---|---|---|
| **Local** | مشروع Supabase تطويري (أو Supabase CLI محلي) | بيانات اختبارية فقط؛ تفعيل RLS محلياً لاختبار العزل |
| **Staging** | مشروع Supabase مستقل مخصص للاختبار | بيانات محاكاة لا تخلط مع الإنتاج؛ مفاتيح مستقلة |
| **Production** | مشروع Supabase مُدار باشتراك يدعم النسخ الاحتياطي الآلي | تفعيل RLS إلزامياً على جميع الجداول؛ وصول DB محصور بالـ Backend |

### 4.2 قواعد المخطط والفهارس والنسخ الاحتياطي
- **إدارة التغييرات (Migrations):** جميع التغييرات على الكيانات الـ 16 والكيانات المساندة الـ 4 (`backend-plan.md` القسم 6.1) تُدار عبر ملفات SQL Migrations مراجَعة مع ملاحظات التراجع (Rollback).
- **الأداء (`8.2`):** الالتزام بالفهارس الزمنية المركبة `(device_id, occurred_at DESC)` والقيد الجزئي `UNIQUE (user_id) WHERE is_active = true` لضمان جهاز واحد نشط لكل حساب.
- **النسخ الاحتياطي والتعافي (Backups & Recovery):**
  - تفعيل النسخ الاحتياطي اليومي الآلي لـ PostgreSQL في Supabase Production.
  - توثيق وتجربة استعادة نسخة احتياطية (Restore Test) في بيئة معزولة قبل الإطلاق الفعلي.
  - مراعاة تقليص الحجم الزمني وفق سياسة الاحتفاظ بالبيانات فور حسمها (`Open Question 3`).

### 4.3 التخزين المحلي على Windows 11 (`agent/`)
- يستخدم Python Agent قاعدة **SQLite** محلية داخل مجلد بيانات التطبيق المحصور بصلاحيات المستخدم/الخدمة (`%LOCALAPPDATA%` أو `%PROGRAMDATA%` وفق وضع التشغيل).
- يُخزَّن `deviceToken` محمياً عبر آليات نظام Windows (مثل **Windows DPAPI / Credential Manager**) ولا يُحفظ كنص صريح مكشوف أو بجانب كلمة مرور المستخدم.

---

## 5. المهام الخلفية والطوابير والخدمات الخارجية (Background Jobs & OpenAI API)

### 5.1 تشغيل المهام المجدولة للـ Backend (`backend/app/jobs/`)
- تتضمن وظيفتين محددتين في `backend-plan.md`:
  1. `periodic_reports.job.py`: توليد `periodic_reports` اليومية والأسبوعية (`FR-09`).
  2. `device_staleness.job.py`: فحص `last_seen_at` وتحديث حالة الاتصال (`stale` / `offline`).
- **ضمان عدم التكرار عند التوسع (Idempotent Scheduling):**
  - يُشغَّل المجدول كعملية خلفية واحدة مخصصة (أو داخل نسخة واحدة في MVP مع قيد فريد في PostgreSQL `(device_id, period_type, period_start)` و`dedup_key` للإشعارات) بحيث لا يؤدي إعادة التشغيل أو وجود أكثر من Worker في FastAPI إلى توليد تقارير أو تنبيهات مكررة.

### 5.2 التكامل التشغيلي مع OpenAI API
- **حدود الشبكة والمهل (Timeouts & Retries):** ضبط مهلة طلب صريحة عند استدعاء OpenAI API من Backend.
- **التدهور الآمن (Graceful Degradation — `FR-10`):** إذا تعطل OpenAI API أو انقطع الاتصال السحابي من جهة الخادم، ترجع نقاط `/chat/sessions/:id/messages` والتحليل الذكي `503 AI_UNAVAILABLE`، **بينما يستمر** استقبال نبضات Agent ومزامنة القياسات والأحداث (`POST /agent/sync/batch`) ولوحة التحكم والسجل التاريخي بالعمل بشكل طبيعي تماماً.

---

## 6. تغليف ونشر برنامج Windows 11 Agent

نظراً لأن الإصدار الأول يستهدف **حاسوب Windows 11 حقيقي** (`Cahier_charge.md` القسم 2.1 و10.2 و13 و16):
- **الحزمة والتثبيت:** تغليف `agent/` كحزمة تنفيذية قياسية لنظام Windows 11 (مثلاً مثبت Windows installer + خدمة/مهمة خلفية + واجهة الإعداد والربط الأولية) مرفقة بدليل تثبيت واضح (`القسم 13 — المرحلة 6`).
- **أقل الصلاحيات (Least Privilege — القسم 16):**
  - تشغيل عملية المراقبة الدورية بأقل صلاحيات ممكنة لقراءة القياسات وأحداث النظام المسموح بها، وعدم تشغيلها بصلاحيات إدارية دائمة غير مبررة.
  - إذا تطلبت وظيفة إصلاح محددة ومعتمدة صلاحية مرتفعة، تُطلب بأضيق نطاق ممكن وفي سياق التحقق الصارم من الموافقة الصريحة.
- **التحقق من التوافق:** يرسل Agent حقل `agentVersion` و`osName` عند الربط وفي كل نبضة؛ يرفض الخادم أي نظام غير Windows 11 (`422 UNSUPPORTED_OS`).

---

## 7. إدارة البيئات ومتغيرات البيئة والأسرار (Environments & Secrets)

### 7.1 جدول البيئات

| البيئة | الهدف | قاعدة البيانات والذكاء الاصطناعي | قواعد التشغيل |
|---|---|---|---|
| **Local** | التطوير والاختبار على جهاز المطور وWindows 11 | Supabase Dev + مفتاح OpenAI اختباري | ملف `.env.local` (غير مرفوع في Git)، `VITE_USE_MOCKS` متاح في التطوير فقط |
| **Staging** | التحقق قبل الإطلاق على جهاز حقيقي | مشروع Supabase Staging + مفتاح OpenAI Staging | HTTPS إلزامي لتجربة PWA + Agent، أسرار في مدير أسرار المنصة |
| **Production** | التشغيل الفعلي للمنتج (MVP) | مشروع Supabase Production + مفتاح OpenAI Production | HTTPS/TLS إلزامي، تدوير دوري للأسرار، عدم تفعيل `debug` |

### 7.2 قائمة متغيرات البيئة (لا تُرفع ملفات `.env` إلى Git؛ يُوفَّر `.env.example` بقيم مرجعية آمنة فقط)

**Backend (`backend/.env`):**
```text
APP_ENV=local | staging | production
API_HOST=0.0.0.0
API_PORT=8000
CORS_ALLOWED_ORIGINS=http://localhost:5173
SUPABASE_URL=https://<project>.supabase.co
SUPABASE_ANON_KEY=<public-anon-key>
SUPABASE_SERVICE_ROLE_KEY=<server-only-secret>
DATABASE_URL=postgresql://...
OPENAI_API_KEY=<server-only-secret>
OPENAI_MODEL=<configured-model-name>
DEVICE_TOKEN_SIGNING_SECRET=<server-only-secret>
```

**Frontend (`frontend/.env`):**
```text
VITE_API_BASE_URL=http://localhost:8000/v1
VITE_USE_MOCKS=false
```
*(قيد أمني صارم: يُحظر تماماً وضع `OPENAI_API_KEY` أو `SUPABASE_SERVICE_ROLE_KEY` أو `DEVICE_TOKEN_SIGNING_SECRET` في أي متغير `VITE_*`).*

**Windows 11 Agent (`agent` config):**
```text
AGENT_API_BASE_URL=https://api.<domain>/v1
```
*(لا يحتوي Agent على أي مفتاح OpenAI ولا كلمة مرور المستخدم؛ يحصل على `deviceToken` ديناميكياً بعد إتمام `POST /agent/link/complete`).*

---

## 8. استراتيجية النشر وخطوط التحقق (Deployment & CI/CD)

### 8.1 استضافة المكونات (MVP — قابلة للتنفيذ بأي مزود سحابي قياسي)
- **Frontend (`React + Vite + PWA`):** استضافة ملفات ثابتة مع دعم CDN وHTTPS وSPA fallback routing (مثل Vercel / Netlify / Cloudflare Pages).
- **Backend (`FastAPI` + Scheduler):** خدمة تطبيقات Python تدعم Uvicorn/ASGI وHTTPS التلقائي ومتغيرات الأسرار المحمية (مثل Render / Railway / Fly.io أو خادم سحابي مُدار).
- **Database & Auth:** Supabase Managed Cloud.

### 8.2 مراحل التحقق الآلي (CI Pipeline) قبل الترقية (`Local → Staging → Production`)
1. **Frontend:** فحص الصياغة (`lint`)، فحص الأنواع (`typecheck`)، اختبارات الواجهة، بناء الإنتاج (`npm run build`)، والتأكد من خلو مخرجات `dist/` من أي أسرار.
2. **Backend:** فحص الصياغة والأنواع، اختبارات الوحدة والتكامل وRLS (`pytest`)، والتحقق من ترحيلات SQL.
3. **Agent (Windows 11):** اختبارات الوحدة لمحفظة الوظائف المعتمدة وطابور SQLite، وبناء حزمة Windows التنفيذية.
4. **ترقية النشر:** نشر تلقائي أو شبه تلقائي إلى Staging بعد نجاح الاختبارات، ونشر إلى Production بموافقة يدوية ومراجعة التغييرات الأمنية أولاً.

---

## 9. المراقبة والسجلات والتنبيهات التشغيلية (Monitoring & Logging)

### 9.1 قواعد التسجيل (Logging Policy)
- **Backend:** سجلات JSON مهيكلة إلى `stdout/stderr` تتضمن `timestamp`, `level`, `request_id`, `endpoint`, `status_code`, `latency_ms`.
- **Agent:** سجلات محلية دورية محدودة الحجم (Log Rotation) على Windows 11 لتتبع أخطاء الجمع أو المزامنة دون استهلاك مساحة القرص.
- **قائمة الحظر الصارمة في السجلات:** يُحظر تماماً تسجيل كلمات المرور، رموز JWT / Refresh، `deviceToken`، `linkingCode`، `OPENAI_API_KEY`، `SUPABASE_SERVICE_ROLE_KEY`، أو أي بيانات شخصية من جهاز المستخدم.

### 9.2 المؤشرات والتنبيهات التشغيلية المطلوبة قبل الإطلاق
- توفر نقاط الصحة واستجابة `FastAPI` (نسبة أخطاء `5xx` وكمون `p95` خصوصاً في `/agent/sync/batch` و`/dashboard`).
- حالة فشل أو تأخر المهام المجدولة (`periodic_reports.job.py` و`device_staleness.job.py`).
- نسبة أخطاء واستجابات المهلة من `OpenAI API` (`503 AI_UNAVAILABLE`).
- صحة اتصال PostgreSQL واستهلاك المساحة ونجاح النسخ الاحتياطي اليومي في Supabase.

---

## 10. الأمان والنسخ الاحتياطي والتعافي وقابلية التوسع

### 10.1 مراجعة الأمان الميدانية
- إلزام HTTPS/TLS في جميع القنوات؛ تدوير أي سر فور الاشتباه بتسربه.
- تفعيل Rate Limiting على نقاط المصادقة (`/auth/login`, `/auth/register`, `/auth/refresh`) ونقاط الربط (`/devices/link-requests`, `/agent/link/complete`) ونقاط المحادثة/التشخيص لحماية مفاتيح OpenAI وحسابات المستخدمين.
- التحقق الدوري من تفعيل RLS على كل جدول جديد قبل دمجه.

### 10.2 التعافي من الأعطال (Recovery)
- **انقطاع الإنترنت عن حاسوب المستخدم:** استمرار Agent في الحفظ بـ SQLite محلياً والمزامنة التلقائية بالترتيب عند عودة الاتصال (`FR-10`).
- **تعطل أو إعادة تشغيل خادم FastAPI:** لأن الخادم عديم الحالة (Stateless) والبيانات في Supabase، يعيد Agent المحاولة بأمان بفضل `batchId` و`executionId` دون فقد أو تكرار (`8.1`).
- **فقدان بيانات أو خطأ ترحيل SQL:** الاستعادة من النسخة الاحتياطية اليومية في Supabase + تنفيذ خطة التراجع عن الترحيل.

### 10.3 قابلية التوسع (`8.4`)
- **MVP:** نسخة Frontend عبر CDN، نسخة/نسختان FastAPI + عملية مجدول واحدة (أو مقفولة بقيد DB)، وSupabase Managed، كافية لتشغيل موثوق على الأجهزة الأولى.
- **التوسع المستقبلي:** فصل المهام الخلفية كخدمة Worker مستقلة، وإضافة أتمتة توزيع وتحديث Agent، دون كسر العقود الحالية (علماً بأن أي دعم لأجهزة متعددة لكل حساب أو أنظمة تشغيل غير Windows 11 يتطلب مراجعة مستقلة وفق القسم 16 من `Cahier_charge.md`).

---

## 11. الافتراضات والأسئلة المفتوحة

### 11.1 الأسئلة المفتوحة
1. **اختيار مزود الاستضافة الفعلي:** تحدد هذه الخطة المتطلبات التقنية للاستضافة (Static CDN للواجهة + Python ASGI للخادم + Supabase)، بينما يُحسم المزود النهائي (مثل Render/Railway/Cloudflare/Vercel) حسب الميزانية والمنطقة الجغرافية عند الإعداد.
2. **الأحجام وحمل القياسات الرقمي (`القسم 16`):** يعتمد تقدير سعة التخزين ونطاق التردد في Supabase على فترات قياس المؤشرات الرقمية التي لم تُحدد بعد.
3. **سياسة الاحتفاظ بالبيانات (`7.4`):** لم تُحدد المدة الرقمية للاحتفاظ بالسجلات التاريخية لضبط وظيفة التنظيف/الأرشفة الدورية في Supabase.
4. **قنوات التنبيه الإضافية (`FR-09`):** إذا أُضيف مستقبلاً دعم Web Push (VAPID) أو البريد الإلكتروني بجانب التنبيهات داخل التطبيق، ستُضاف متغيرات أسرارها ومكوناتها ضمن تحديث موثق للعقد والبنية التحتية.

### 11.2 الافتراضات الموثقة (Assumptions)
- **A-INF-01 (استقلالية المجدول في MVP):** يُفترض تشغيل المهام الخلفية المحدودة (`periodic_reports`, `device_staleness`) ضمن عملية مجدول خفيفة أو خدمة Cron تابعة لبيئة نشر FastAPI مع قفل/قيود تفرد في PostgreSQL، بدلاً من إدخال بنية Redis/Celery في MVP.
- **A-INF-02 (التطوير المحلي المباشر للـ Backend والـ Frontend):** يُفترض تشغيل `uvicorn` للخادم و`vite` للواجهة مباشرة أثناء التطوير المحلي دون اشتراط Docker Compose، مع قابلية إضافة حاوية للنشر في Staging/Production إذا تطلب مزود الاستضافة ذلك.
- **A-INF-03 (تخزين اعتماد Agent على Windows 11):** يُفترض استخدام آلية حماية محلية لنظام Windows (مثل DPAPI / Windows Credential Manager) لحماية `deviceToken` على قرص المستخدم.
