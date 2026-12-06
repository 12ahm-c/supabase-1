# فني حاسوب ذكي — خطة تنفيذ الخادم الخلفي (Backend Implementation Plan)

**الإصدار:** 1.0 (MVP)  
**الوثائق المرجعية المعتمدة:**
- `Cahier_charge.md` (الإصدار 1.1 — الهيكل والتنظيم والمتطلبات)
- `new files/architecture.md` (الإصدار 1.0 — التصور المعماري)
- `new files/api-contract.md` (الإصدار 1.0 — عقد 38 نقطة نهاية: 32 للويب + 6 للـ Agent)

تُعد هذه الوثيقة الخطة التنفيذية التفصيلية لبناء **FastAPI Backend** وطبقة البيانات في **Supabase + PostgreSQL** وتنسيقها مع **Python Agent** و**OpenAI API**، بما يتيح التطوير المتوازي مع فريق الواجهة الأمامية (Frontend) دون المساس بعقد API أو قواعد الأمان.

---

## فهرس المحتويات

1. الغرض وحدود المسؤولية (Ownership & Boundaries)
2. البيئة التشغيلية والتقنيات المعتمدة
3. القواعد الهندسية والأمنية للـ Backend
4. التوافق مع عقد API ومعالجة ملاحظات التحقق
5. المعمارية الداخلية للوحدات (Modules, Services, Repositories)
6. طبقة البيانات ومخطط PostgreSQL وسياسات RLS
7. خطة التنفيذ التدريجية (6 مراحل تنفيذية)
8. آليات العمل الخلفية والأحداث والتخزين المؤقت والاختبار
9. حدود التنسيق مع Python Agent (Windows 11)
10. معايير الإنجاز (Backend Definition of Done)
11. الافتراضات والأسئلة المفتوحة

---

## 1. الغرض وحدود المسؤولية (Ownership & Boundaries)

### 1.1 ما يملكه الـ Backend
- `backend/app/**`: تطبيق **FastAPI** وفق نمط Monolithe Modulaire.
- `backend/migrations/**` (أو ترحيلات Supabase SQL): تعريف الجداول والفهارس وسياسات **Row Level Security (RLS)**.
- المحول الآمن لـ **OpenAI API** (يُستدعى من الخادم فقط، مع إخفاء المفاتيح تماماً عن تطبيق الويب والـ Agent).
- المهام المجدولة (Background Jobs) لتوليد التقارير اليومية/الأسبوعية، كشف انقطاع اتصال الجهاز، ومنع تكرار الإشعارات البسيطة.
- اختبارات الوحدة والتكامل والأمان (`backend/tests/**`).

### 1.2 ما لا يملكه الـ Backend (حدود الفصل)
- **لا يعدّل واجهة المستخدم (`frontend/**`):** تتواصل الواجهة مع Backend حصراً عبر عقد `new files/api-contract.md`.
- **لا ينفّذ مباشرة على نظام Windows 11:** جميع القياسات وجمع الأحداث وتنفيذ الفحوصات والإصلاحات المحددة مسبقاً يتم عبر `agent/**` بعد تفويض من الخادم وموافقة المستخدم الصريحة.

---

## 2. البيئة التشغيلية والتقنيات المعتمدة

وفق القسم 4 من `Cahier_charge.md`:
- **إطار العمل:** Python + **FastAPI** + **Pydantic v2** (للتحقق الصارم من الطلبات والاستجابات) + **Uvicorn/ASGI**.
- **قاعدة البيانات والمصادقة:** **Supabase** (Auth + PostgreSQL + RLS).
- **الذكاء الاصطناعي:** **OpenAI API** (عبر عميل HTTP/SDK رسمي في الخادم فقط).
- **الاختبارات:** `pytest` + `httpx` (`TestClient` / `AsyncClient`).
- **متغيرات البيئة الأساسية (لا تُحفظ في الكود):**
  - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`
  - `OPENAI_API_KEY`, `OPENAI_MODEL`
  - `DEVICE_TOKEN_SIGNING_SECRET` (أو آلية تجزئة/توقيع اعتمادات الأجهزة)
  - `APP_ENV`, `CORS_ALLOWED_ORIGINS`

---

## 3. القواعد الهندسية والأمنية للـ Backend

1. **فصل الطبقات (Separation of Concerns):**
   - `router.py` (Controller): رفيع؛ مسؤول عن تحليل الطلب، حقن الاعتماديات (Auth/DB)، استدعاء الخدمة، وإرجاع الغلاف القياسي.
   - `service.py`: يحتوي منطق العمل بالكامل (قواعد التشخيص، التحقق من الموافقة، حساب حالة الاتصال، منع التكرار).
   - `repository.py`: استعلامات PostgreSQL/Supabase فقط، مع احترام سياق المستخدم وسياسات RLS.
2. **المصادقة المزدوجة والمعزولة:**
   - نقاط الويب (32 نقطة): تتحقق عبر `get_current_user` من صحة JWT الصادر من Supabase Auth واستخراج `user_id`.
   - نقاط Agent (6 نقاط): تتحقق عبر `get_current_agent` من تطابق `X-Device-Id` مع `Authorization: Bearer <deviceToken>` ومراجعة حالة السجل في `device_credentials` عند كل طلب للتأكد من عدم إبطاله (`revoked_at IS NULL`).
   - **قاعدة حاسمة:** لا يُعتمد على حمولة JWT وحدها في القرارات الحساسة دون التحقق من ملكية `device_id` للمستخدم وحالة الاعتماد في قاعدة البيانات (`Cahier_charge.md` 7.2).
3. **حظر الأوامر الحرة ومنع هلوسة AI (`FR-04`, `FR-06`):**
   - أي اقتراح إصلاح أو فحص يجب أن يُطابَق مع معرّفات القائمة المعتمدة (`Predefined Repair Catalog` / `Predefined Check Catalog`).
   - إذا أصدر نموذج OpenAI API مخرجاً غير مطابق أو يقترح أمراً خارج القائمة، يُرفض في طبقة الخدمة (`422 INVALID_REPAIR_ACTION`) ولا يُرسل للـ Agent أبداً.
4. **الإصلاح بالموافقة الصريحة ومنع التكرار (`FR-06`, `8.1`, `14`):**
   - لا تُنشأ مهمة في `repair_executions` إلا بعد تسجيل سجل في `repair_approvals` بقرار `approved` و`acknowledged_risks = true`.
   - كل مهمة إصلاح تحمل `execution_id` فريداً؛ أي إعادة إرسال لنتيجة أو قرار مكرر يُجاب بـ `409 DUPLICATE_EXECUTION` أو `409 INVALID_STATE`.
5. **أمانة البيانات (`FR-03`, `FR-08`, `14`):**
   - إذا كانت البطارية أو الحرارة غير مقروءة (`null`)، تُحفظ وتُعاد كـ `null` مع `availability = "unavailable"`.
   - تُحسب حالة الجهاز (`online` / `offline` / `stale`) في كل استجابة لوحة تحكم أو قياس بناءً على `last_seen_at`، ولا تُعرض البيانات القديمة على أنها حية.
6. **عدم اختراع محتوى `ressources/`:**
   - تُبنى جداول وآليات القراءة لقواعد الفحص، ومقالات `knowledge_articles`، وقائمة الإصلاحات المعتمدة، وأكواد أحداث Windows كـ **هياكل قابلة للتغذية (Data-Driven Registries)** دون حشو بيانات مخترعة في الكود.

---

## 4. التوافق مع عقد API ومعالجة ملاحظات التحقق

يلتزم التنفيذ بنسبة 100% بـ `new files/api-contract.md`:
- **غلاف الاستجابة الموحد:** `{ "success": bool, "data": ..., "error": { "code", "message", "fields" } | null, "meta": ... | null }` (باستثناء `204 No Content`).
- **رموز الأخطاء:** مطابقة تماماً للملحق ب في `api-contract.md` (`AUTH_REQUIRED`, `TOKEN_EXPIRED`, `TOKEN_INVALID`, `FORBIDDEN`, `APPROVAL_REQUIRED`, `NOT_FOUND`, `VALIDATION_ERROR`, `DUPLICATE`, `DUPLICATE_EXECUTION`, `DEVICE_LIMIT_REACHED`, `DEVICE_NOT_LINKED`, `INVALID_STATE`, `UNSUPPORTED_OS`, `INVALID_REPAIR_ACTION`, `AI_UNAVAILABLE`, `INTERNAL`).
- **الترقيم والأنواع:** `?page=1&limit=20` (حد أقصى 100)، معرّفات `UUID v4`، طوابع زمنية `ISO 8601 UTC`، والترتيب في السجلات حسب `occurred_at` الأصلي.
- **تغطية ملاحظات التحقق من Phase 2 أثناء التنفيذ:**
  1. **تطبيق `404 NOT_FOUND` على جميع نقاط `:id` و`:taskId` و`:executionId`:** في `GET /chat/sessions/:id/messages`، `GET /repairs/proposals/:id`، `POST /repairs/proposals/:id/decision`، `GET /reports/:id`، `PATCH /notifications/:id/read`، `POST /agent/tasks/:taskId/diagnostic-result`، و`POST /agent/repairs/:executionId/result` (مع إرجاع `404` أيضاً عند عدم ملكية المستخدم للمورد لضمان العزل).
  2. **توحيد DTOs السجلات والملخصات في `app/schemas/`:**
     - `FaultRepairHistoryItem`: `{ id, entryType ("fault" | "diagnostic" | "repair"), title, status, severityOrClassification, occurredAt, proposalId?, executionId?, approvalDecision?, verificationStatus? }`.
     - `SoftwareUpdateHistoryItem`: `{ id, category ("installed_software" | "software_updates"), nameOrTitle, actionOrStatus, version, publisherOrType, occurredAt }`.
     - `KnowledgeArticle`: `{ id, slug, title, category, symptomsSummary, diagnosticGuidance, safeSolutionsSummary, updatedAt }`.
     - `DeviceSummary`, `DiagnosticSessionSummary`, `RepairProposalSummary`, `RepairSummary`, `PeriodicReportSummary`: إسقاطات محددة الحقول متوافقة مع الكيانات الكاملة في الملحق أ من `api-contract.md`.
     - تضمين `connectionState` و`isStale` صراحةً في استجابة `GET /metrics/latest`.
     - تضمين `suggestedDiagnosticSessionId` و`suggestedProposalId` في نموذج `ChatMessage` المخزن والمُرجَع.
  3. **تفريق `201` مقابل `202` في `POST /diagnostics/sessions`:** إرجاع `201 Created` مع رسالة بدء الفحص عند اتصال Agent (`connectionState == "online"`)، وإرجاع `202 Accepted` مع `"تم جدولة الفحص وبانتظار عودة اتصال Agent"` عند عدم اتصاله.

---

## 5. المعمارية الداخلية للوحدات (Modules, Services, Repositories)

### 5.1 هيكل مجلد `backend/app/`

```text
backend/app/
├── main.py                         # تهيئة FastAPI، تسجيل الـ Routers، CORS، Error Handlers
├── core/
│   ├── config.py                   # Pydantic BaseSettings لمتغيرات البيئة
│   ├── security.py                 # التحقق من Supabase JWT وتجزئة/تحقق deviceToken
│   ├── dependencies.py             # get_current_user, get_current_agent, get_owned_device
│   ├── exceptions.py               # استثناءات النطاق المربوطة برموز Error Codes
│   ├── envelope.py                 # دوال بناء { success, data, error, meta }
│   └── logging.py                  # تسجيل بنيوي مع request_id
├── db/
│   ├── client.py                   # اتصال Supabase / PostgreSQL Pool
│   └── base_repository.py          # دوال مساعدة للترقيم والعزل
├── modules/
│   ├── auth/                       # router, service, schemas, repository
│   ├── devices/                    # router, service, schemas, repository
│   ├── telemetry/                  # router, service, schemas, repository (يشمل dashboard)
│   ├── diagnostics/                # router, service, rule_engine, kb_repo, openai_adapter, verifier
│   ├── chat/                       # router, service, context_builder, schemas, repository
│   ├── repairs/                    # router, service, catalog_registry, schemas, repository
│   ├── history/                    # router, service, schemas, repository
│   ├── reports/                    # router, service, alert_dedup, schemas, repository
│   └── privacy/                    # router, service, schemas, repository
└── jobs/
    ├── scheduler.py                # منسّق المهام الدورية (تقارير، كشف انقطاع الاتصال)
    ├── periodic_reports.job.py     # توليد التقارير اليومية والأسبوعية
    └── device_staleness.job.py     # تحديث حالة stale/offline دون تلويث البيانات
```

### 5.2 خريطة المسؤوليات والتبعيات بين الوحدات

| الوحدة | المسؤولية | الاعتماديات الداخلية | نقاط النهاية المرتبطة |
|---|---|---|---|
| `auth` | التسجيل، الدخول، تجديد الرمز، الخروج، الملف الشخصي | `core.security`, Supabase Auth, `devices` (لملخص الربط) | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| `devices` | قيد الجهاز الواحد، طلبات الربط المؤقتة، إكمال الربط من Agent، إصدار وإبطال `device_credentials`، فك الربط | `auth`, `privacy` (عند `deleteDeviceData=true`) | `GET /devices/current`, `POST /devices/link-requests`, `POST /agent/link/complete`, `POST /devices/current/credentials/revoke`, `DELETE /devices/current` |
| `telemetry` | نبضات Agent، استقبال الدفعات بـ Idempotency، حساب `connectionState`/`isStale`، تجميع لوحة التحكم، قياسات التاريخ والاتجاهات | `devices`, `reports` (لإشعارات الأعطال الخطيرة), `diagnostics` (لاكتشاف الشذوذ) | `POST /agent/heartbeat`, `POST /agent/sync/batch`, `GET /dashboard`, `GET /metrics/latest`, `GET /metrics/history` |
| `diagnostics` | إدارة جلسات التشخيص، محرك القواعد، قراءة `knowledge_articles`، استدعاء OpenAI API للتفسير، جدولة مهام Agent، التحقق قبل/بعد | `devices`, `telemetry`, `history`, `repairs` | `POST/GET /diagnostics/sessions`, `GET /diagnostics/sessions/:id`, `GET /knowledge-articles/:id`, `GET /agent/tasks/pending`, `POST /agent/tasks/:taskId/diagnostic-result` |
| `chat` | جلسات ورسائل المحادثة الموحدة، بناء سياق الجهاز المصرح به، استدعاء OpenAI بشخصية الفني (3.2)، ربط التشخيص/الإصلاح | `devices`, `telemetry`, `diagnostics`, `repairs` | `GET/POST /chat/sessions`, `GET/POST /chat/sessions/:id/messages` |
| `repairs` | التحقق من القائمة المعتمدة، إنشاء المقترحات، تسجيل الموافقات/الرفض (`repair_approvals`)، تفويض وتوثيق التنفيذ وإعادة الفحص | `devices`, `diagnostics` | `GET /repairs/proposals`, `GET /repairs/proposals/:id`, `POST /repairs/proposals/:id/decision`, `POST /agent/repairs/:executionId/result` |
| `history` | استعلامات ذاكرة الحاسوب الزمنية (الأعطال/الإصلاحات، البرامج/التحديثات) | `devices`, `telemetry`, `diagnostics`, `repairs` | `GET /history/faults-repairs`, `GET /history/software-updates` |
| `reports` | توليد التقارير اليومية/الأسبوعية، التنبيهات الفورية للأعطال الخطيرة، منع تكرار التنبيهات البسيطة | `devices`, `telemetry`, `diagnostics`, `repairs` | `GET /reports`, `GET /reports/:id`, `GET /notifications`, `PATCH /notifications/:id/read`, `PATCH /notifications/read-all` |
| `privacy` | عرض نطاق الجمع وسياسة الاحتفاظ، حذف بيانات الجهاز بشكل ذري عند التأكيد الصريح | `devices` وكافة جداول الجهاز | `GET /privacy/collection-scope`, `DELETE /privacy/device-data` |

---

## 6. طبقة البيانات ومخطط PostgreSQL وسياسات RLS

### 6.1 الكيانات المعتمدة (`Cahier_charge.md` القسم 9 + افتراضات `architecture.md`)

1. **الكيانات الـ 16 الأصلية من `Cahier_charge.md`:**
   - `profiles` (`id` UUID PK ← `auth.users.id`, `email`, `full_name`, `created_at`)
   - `devices` (`id` UUID PK, `user_id` FK, `device_name`, `os_name`, `os_version`, `architecture`, `agent_version`, `is_active`, `last_seen_at`, `last_sync_at`, `linked_at`, `unlinked_at`) — **قيد فريد جزئي (Partial Unique Index):** `UNIQUE (user_id) WHERE is_active = true` لفرض جهاز واحد نشط لكل حساب في قاعدة البيانات نفسها!
   - `device_credentials` (`id` UUID PK, `device_id` FK, `token_hash`, `issued_at`, `expires_at`, `revoked_at`)
   - `metric_samples` (`id` UUID PK, `device_id` FK, `client_record_id`, `occurred_at`, `synced_at`, `cpu_percent`, `ram_percent`, `ram_used_mb`, `ram_total_mb`, `storage_used_percent`, `storage_free_gb`, `battery_percent`, `battery_status`, `temperature_c`, `temperature_status`) — قيد فريد `(device_id, client_record_id)`.
   - `system_events` (`id` UUID PK, `device_id` FK, `client_record_id`, `occurred_at`, `synced_at`, `log_source`, `event_code`, `severity`, `provider_name`, `summary`) — قيد فريد `(device_id, client_record_id)`.
   - `installed_software` (`id` UUID PK, `device_id` FK, `client_record_id`, `occurred_at`, `synced_at`, `action`, `software_name`, `version`, `publisher`) — قيد فريد `(device_id, client_record_id)`.
   - `software_updates` (`id` UUID PK, `device_id` FK, `client_record_id`, `occurred_at`, `synced_at`, `update_type`, `title`, `version`, `status`) — قيد فريد `(device_id, client_record_id)`.
   - `diagnostic_sessions` (`id` UUID PK, `device_id` FK, `user_id` FK, `status`, `trigger_source`, `symptom_description`, `summary`, `created_at`, `completed_at`) + مهام الفحص المرتبطة بالجلسة (`diagnostic_tasks` أو عمود/جدول مرتبط لتتبع `task_id` و`check_key` وحالته عند Agent).
   - `diagnostic_findings` (`id` UUID PK, `session_id` FK, `classification`, `confidence_level`, `title`, `explanation`, `evidence` JSONB, `checked_items` JSONB, `unchecked_items` JSONB, `knowledge_article_id` FK nullable)
   - `knowledge_articles` (`id` UUID PK, `slug` unique, `title`, `category`, `symptoms_summary`, `diagnostic_guidance`, `safe_solutions_summary`, `updated_at`)
   - `repair_proposals` (`id` UUID PK, `device_id` FK, `session_id` FK, `finding_id` FK nullable, `action_key`, `title`, `what_will_change`, `why_proposed`, `risks_and_side_effects`, `status`, `created_at`)
   - `repair_approvals` (`id` UUID PK, `proposal_id` FK UNIQUE, `user_id` FK, `decision`, `acknowledged_risks`, `risks_displayed_snapshot`, `note`, `decided_at`) — القيد `UNIQUE(proposal_id)` يضمن عدم تكرار القرار على نفس المقترح.
   - `repair_executions` (`id` UUID PK, `proposal_id` FK UNIQUE, `approval_id` FK UNIQUE, `device_id` FK, `action_key`, `status`, `executed_at`, `verification_status`, `before_state` JSONB, `after_state` JSONB, `error_message`)
   - `notifications` (`id` UUID PK, `user_id` FK, `device_id` FK, `severity`, `title`, `body`, `reason`, `source`, `dedup_key`, `is_read`, `read_at`, `created_at`)
   - `periodic_reports` (`id` UUID PK, `user_id` FK, `device_id` FK, `period_type`, `period_start`, `period_end`, `health_summary`, `changes_summary` JSONB, `faults_count`, `repairs_count`, `created_at`)
   - `sync_queue` (`id` UUID PK, `device_id` FK, `batch_id` UNIQUE, `received_at`, `accepted_counts` JSONB, `status`) — سجل تتبع دفعات المزامنة ومنع تكرار الدفعة (`Idempotency`).

2. **كيانات مساندة لازمة لتحقيق متطلبات `Cahier_charge.md` (بموجب `architecture.md` `A-03` و`api-contract.md`):**
   - `device_link_requests` (`id` UUID PK, `user_id` FK, `code_hash`, `consent_confirmed`, `expires_at`, `consumed_at`, `created_at`) — لإدارة رمز الربط المؤقت قصير العمر في `POST /devices/link-requests` و`POST /agent/link/complete`.
   - `chat_sessions` (`id` UUID PK, `user_id` FK, `device_id` FK nullable, `title`, `diagnostic_session_id` FK nullable, `created_at`, `updated_at`).
   - `chat_messages` (`id` UUID PK, `session_id` FK, `role`, `content`, `confidence_level`, `checked_items` JSONB, `unchecked_items` JSONB, `suggested_diagnostic_session_id` FK nullable, `suggested_proposal_id` FK nullable, `created_at`).
   - `diagnostic_tasks` (`id` UUID PK, `session_id` FK, `device_id` FK, `check_key`, `parameters` JSONB, `status`, `raw_findings` JSONB, `error_message`, `issued_at`, `observed_at`) — لتخزين مهام الفحص المسحوبة عبر `GET /agent/tasks/pending` ونتائجها عبر `POST /agent/tasks/:taskId/diagnostic-result`.

### 6.2 الفهرسة وسياسات Row Level Security (RLS)
- **الفهارس الحرجة (`8.2` الأداء):**
  - فهارس مركبة `(device_id, occurred_at DESC)` على `metric_samples`, `system_events`, `installed_software`, `software_updates`.
  - فهرس `(user_id, is_read, created_at DESC)` على `notifications`.
  - فهارس على `(device_id, created_at DESC)` لـ `diagnostic_sessions`, `repair_proposals`, `periodic_reports`.
- **سياسات RLS الإلزامية (`5.4`, `7.2`):**
  - تفعيل `ENABLE ROW LEVEL SECURITY` على جميع الجداول الخاصة بالمستخدمين والأجهزة.
  - الجداول المملوكة مباشرة (`profiles`, `devices`, `notifications`, `periodic_reports`, `chat_sessions`, `device_link_requests`): `auth.uid() = user_id`.
  - الجداول المرتبطة عبر الجهاز (`metric_samples`, `system_events`, `installed_software`, `software_updates`, `diagnostic_sessions`, `diagnostic_findings`, `repair_proposals`, `repair_approvals`, `repair_executions`, `chat_messages`, `sync_queue`, `diagnostic_tasks`): سياسة تتحقق من `EXISTS (SELECT 1 FROM devices d WHERE d.id = device_id AND d.user_id = auth.uid())`.
  - `knowledge_articles`: قراءة للمستخدمين المصادقين (`authenticated`) فقط؛ التعديل محصور بصلاحية الخدمة.
  - **ملاحظة أمنية:** حتى عند استخدام `service_role` في عمليات Agent داخل FastAPI، تُمرّر وتُفرض قيود `device_id` و`user_id` برمجياً في كل Repository، وتُمرَّر ترويسة JWT المستخدم للعمليات المباشرة لضمان الدفاع بالعمق (Defense in Depth).

---

## 7. خطة التنفيذ التدريجية (6 مراحل تنفيذية)

صُمّمت المراحل بحيث يمكن تنفيذ كل مرحلة والتحقق منها عبر `pytest` وتكاملها مباشرة مع Frontend وAgent دون إعادة هيكلة لاحقة:

### المرحلة التنفيذية 1 — التأسيس والمصادقة وربط الحاسوب (`Foundation, Auth & Devices`)
- **المخرجات:**
  - تهيئة مشروع FastAPI (`core/config`, `envelope`, `exceptions`, `logging`) وتثبيت مخطط PostgreSQL الأولي وسياسات RLS.
  - وحدة `auth`: تنفيذ النقاط الـ 5 (`/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`) مع إنشاء سجل `profiles` تلقائياً.
  - وحدة `devices`: تنفيذ النقاط الـ 5 (`/devices/current`, `/devices/link-requests`, `/agent/link/complete`, `/devices/current/credentials/revoke`, `DELETE /devices/current`).
- **قواعد العمل الحرجة:**
  - فرض `UNIQUE (user_id) WHERE is_active = true` (`409 DEVICE_LIMIT_REACHED`).
  - رفض أي نظام تشغيل غير `Windows 11` في `/agent/link/complete` (`422 UNSUPPORTED_OS`).
  - إرجاع النص الإلزامي الحرفي لـ `unlinkedNotice` عند عدم ربط جهاز (`Cahier_charge.md` 5.1 / FR-11).
  - تخزين `token_hash` فقط في `device_credentials` وإرجاع `deviceToken` مرة واحدة عند إتمام الربط.

### المرحلة التنفيذية 2 — استقبال المراقبة والمزامنة والداشبورد (`Telemetry, Sync & Dashboard`)
- **المخرجات:**
  - نقاط Agent: `POST /agent/heartbeat`، `POST /agent/sync/batch`.
  - نقاط الويب: `GET /dashboard`، `GET /metrics/latest`، `GET /metrics/history`.
- **قواعد العمل الحرجة:**
  - التحقق من `batchId` في `sync_queue` و`clientRecordId` في جداول القياسات والأحداث والبرامج والتحديثات لضمان عدم التكرار عند إعادة المحاولة (`FR-10`, `8.1`).
  - حفظ `occurred_at` الأصلي دائماً، وإضافة `synced_at` للخادم دون استبدال وقت الحدوث.
  - حساب `connectionState` (`online` / `offline` / `stale`) و`isStale` بدقة في `/dashboard` و`/metrics/latest`.
  - دعم القيم `null` + `"unavailable"` لحساسات البطارية والحرارة، وتمرير مؤشر `transientSpikesFiltered` في المقارنة التاريخية (`FR-03 ج`).

### المرحلة التنفيذية 3 — ذاكرة الحاسوب والخصوصية (`Device History & Privacy`)
- **المخرجات:**
  - وحدة `history`: تنفيذ `GET /history/faults-repairs` و`GET /history/software-updates` مع الفلترة الزمنية والترقيم.
  - وحدة `privacy`: تنفيذ `GET /privacy/collection-scope` و`DELETE /privacy/device-data` (مع التحقق من `confirmDeletion: true`).
- **قواعد العمل الحرجة:**
  - الترتيب الزمني يعتمد `occurred_at`، والوصول محصور ببيانات جهاز المستخدم نفسه.
  - حذف بيانات الجهاز يحترم الحفاظ على سلامة المراجع أو الإبطال النظيف للربط إن طُلب مع `DELETE /devices/current?deleteDeviceData=true`.

### المرحلة التنفيذية 4 — التشخيص الهجين وقاعدة المعرفة والمحادثة (`Hybrid Diagnostics & Chat`)
- **المخرجات:**
  - وحدة `diagnostics`:
    - `rule_engine.py`: محرك قواعد مستقل يربط الأعراض والقياسات والأحداث باختبارات الفحص المحددة مسبقاً (بدون استدعاء OpenAI لاتخاذ القرار التشخيصي التنفيذي).
    - `kb_repo.py`: استعلامات `knowledge_articles` (`GET /knowledge-articles/:id`).
    - `openai_adapter.py`: عميل OpenAI API المعزول خلف واجهة تجريد (`AIProviderInterface` — القسم 8.4)، يستخدم Structured Outputs لضبط أسلوب الفني (3.2) وإلزام إخراج `confidenceLevel`, `checkedItems`, `uncheckedItems`، والتعامل مع انقطاعه عبر `503 AI_UNAVAILABLE`.
    - نقاط الويب وAgent: `POST/GET /diagnostics/sessions` (`201` عند الاتصال vs `202 waiting_for_agent` عند الانقطاع)، `GET /diagnostics/sessions/:id`، `GET /agent/tasks/pending` (لـ `diagnosticTasks`)، و`POST /agent/tasks/:taskId/diagnostic-result`.
  - وحدة `chat`: `GET/POST /chat/sessions` و`GET/POST /chat/sessions/:id/messages` مع `context_builder.py` الذي يحقن فقط البيانات المصرح بها والمتوفرة فعلاً للجهاز.
- **قواعد العمل الحرجة:**
  - إذا كانت الأدلة غير كافية، ينشئ المحرك حالة `needs_more_checks` أو `undetermined` بدلاً من اقتراح إصلاح غير مبرر (`Cahier_charge.md` القسم 11).
  - فصل واضح في `DiagnosticFinding` بين `confirmed_issue` و`probable_cause` و`recommendation` و`undetermined` (`8.3`).

### المرحلة التنفيذية 5 — الإصلاح الموجّه والموافقة وسجل التدقيق (`Assisted Repairs & Audit`)
- **المخرجات:**
  - `catalog_registry.py`: سجل مهيكل يقرأ تعريفات الوظائف المعتمدة والمختبرة مسبقاً (`actionKey`, `verificationCheckKey`, حدود التغيير والمخاطر) دون السماح بأي نص أمر حر.
  - نقاط الويب: `GET /repairs/proposals`، `GET /repairs/proposals/:id`، `POST /repairs/proposals/:id/decision`.
  - نقاط Agent: توسيع `GET /agent/tasks/pending` لإرجاع `repairTasks` الموافق عليها فقط، وتنفيذ `POST /agent/repairs/:executionId/result`.
- **قواعد العمل الحرجة:**
  - عند `POST /repairs/proposals/:id/decision`: التحقق من `acknowledgedRisks: true` عند الموافقة، حفظ سجل تدقيق غير قابل للتعديل في `repair_approvals` (`user_id`, `risks_displayed_snapshot`, `decision`, `decided_at`)، ومنع تكرار القرار (`409 INVALID_STATE`).
  - عند استلام `/agent/repairs/:executionId/result`: التحقق من تطابق `approvalId` ووجود موافقة صريحة صالحة (`403 APPROVAL_REQUIRED`)، منع التكرار (`409 DUPLICATE_EXECUTION`)، وحفظ نتيجة إعادة الفحص (`beforeState`, `afterState`, `verificationStatus`).

### المرحلة التنفيذية 6 — التقارير والتنبيهات والمهام المجدولة والتحقق الأمني (`Reports, Alerts & Hardening`)
- **المخرجات:**
  - وحدة `reports`: `GET /reports`، `GET /reports/:id`، `GET /notifications`، `PATCH /notifications/:id/read`، `PATCH /notifications/read-all`.
  - `alert_dedup.py`: إصدار إشعارات فورية للأعطال المصنفة `critical` مع حقل `reason` و`source`، ومنع إغراق المستخدم بتنبيهات متكررة للمشكلات البسيطة عبر `dedup_key` ونافذة تجميع (`FR-09`).
  - المهام المجدولة: `periodic_reports.job.py` (توليد التقارير اليومية والأسبوعية بصورة لا تتكرر لنفس الفترة)، و`device_staleness.job.py`.
  - تغطية الاختبارات الحرجة: عزل RLS بين حسابين مختلفين، فك الربط وإبطال اعتماد Agent، مزامنة الانقطاع دون تكرار، رفض الأوامر غير المعتمدة، منع تكرار تنفيذ الإصلاح.

---

## 8. آليات العمل الخلفية والأحداث والتخزين المؤقت والاختبار

- **المهام المجدولة (Background Jobs):** تُدار داخلياً عبر `scheduler.py` (أو عامل مجدول خفيف متوافق مع FastAPI يُحسم اختياره الدقيق في `infra-plan.md`) لتنفيذ:
  1. توليد `periodic_reports` (يومي / أسبوعي) بصورة Idempotent (قيد فريد على `(device_id, period_type, period_start)`).
  2. فحص تجاوز `last_seen_at` لعتبة الاتصال وتحديث `connectionState` إلى `stale` / `offline`.
- **سياسة عدم الحاجة لـ Redis في MVP:** لم يطلب `Cahier_charge.md` ذاكرة تخزين مؤقت خارجية (Redis)؛ تكفي فهارس PostgreSQL المصممة بعناية لقراءة `/dashboard` و`/metrics/history` بكفاءة مع إبقاء البنية بسيطة وقابلة للتوسع (`8.2`).
- **استراتيجية الاختبار (`pytest`):**
  - **Unit Tests:** منطق `rule_engine`، حساب `connectionState`/`isStale`، التحقق من `catalog_registry`، ومنع الأوامر الحرة.
  - **Integration Tests:** جميع مسارات API الـ 38 مع محاكاة `OpenAI API` واختبار قواعد بيانات Supabase/PostgreSQL (بما فيها اختبارات RLS السلبية التي تتحقق أن المستخدم A لا يمكنه قراءة أو تعديل جهاز المستخدم B).

---

## 9. حدود التنسيق مع Python Agent (Windows 11)

رغم أن كود `agent/` منفصل عن `backend/`، يتطلب تكامل النظام التزام عقد التنسيق التالي مع الوحدات الـ 9 في `Cahier_charge.md` (القسم 10.2):
1. **إعداد وربط أولي:** يقرأ Agent موافقة المستخدم الصريحة ويرسل `POST /agent/link/complete` مع `osName = "Windows 11"` ليحصل على `deviceToken` ويحفظه بأمان محلياً دون حفظ كلمة مرور المستخدم.
2. **طابور المزامنة المحلي (`SQLite`):** عند فشل الاتصال بـ `POST /agent/sync/batch`، يُبقي Agent السجلات محلياً بـ `clientRecordId` و`occurredAt` الأصليين ويعيد إرسالها بالترتيب عند عودة الإنترنت.
3. **تنفيذ الفحوصات والإصلاحات المحددة فقط:** يسحب Agent المهام من `GET /agent/tasks/pending`، ويتحقق محلياً من وجود `checkKey` أو `actionKey` في قائمته المعتمدة (مع وجود `approvalId` للإصلاحات)، ثم ينفذ ويعيد الفحص ويرسل النتيجة إلى `POST /agent/tasks/:taskId/diagnostic-result` أو `POST /agent/repairs/:executionId/result`.

---

## 10. معايير الإنجاز (Backend Definition of Done)

لا تُعتبر أي وحدة أو مرحلة خلفية مكتملة إلا بتحقق الشروط التالية:
1. تطابق كامل للمسار، الطريقة، التحقق، غلاف الاستجابة، ورموز الأخطاء مع `new files/api-contract.md`.
2. تطبيق سياسات RLS في Supabase والتحقق من ملكية `device_id` على مستوى الخادم في كل استعلام.
3. حظر تنفيذ أو إصدار أي أمر نظام حر من OpenAI API، واقتصار الإصلاحات على `Predefined Repair Catalog` بعد سجل موافقة صريحة (`repair_approvals`).
4. نجاح اختبارات الوحدة والتكامل (بما فيها اختبارات العزل بين الحسابات، انقطاع الاتصال والمزامنة دون تكرار، ومنع تكرار الإصلاح).
5. توثيق OpenAPI/Swagger التلقائي من FastAPI متاح ومحدّث ومطابق للعقد (`8.4`).

---

## 11. الافتراضات والأسئلة المفتوحة

### 11.1 الأسئلة المفتوحة (تُحسم قبل/أثناء تغذية المحتوى الفعلي أو النشر)
1. **قائمة الإصلاحات والفحوصات و`Event IDs` ومقالات `knowledge_articles` (`القسم 16` وغياب `ressources/`):** يبني الـ Backend السجلات والقواعد بشكل هيكلي (`catalog_registry` و`knowledge_articles`) دون اختراع محتوى فعلي، وبانتظار تزويد المحتوى المعتمد.
2. **العتبات الزمنية الرقمية (`القسم 16`):** فترات قياس المؤشرات، وعتبة اعتبار الجهاز `stale` أو `offline`، ونافذة منع تكرار التنبيهات البسيطة (`alert_dedup`).
3. **توقيت توليد التقارير وقنوات التنبيه الإضافية (`FR-09`):** توقيت تشغيل `periodic_reports.job.py` (اليومي/الأسبوعي) وهل تُرسل التنبيهات الحرجة عبر PWA Web Push / البريد الإلكتروني إضافةً إلى `notifications` داخل التطبيق.
4. **سياسة الاحتفاظ بالبيانات (`7.4`):** المدة الرقمية للاحتفاظ بالسجلات قبل الأرشفة أو الحذف التلقائي.

### 11.2 الافتراضات الموثقة (Assumptions)
- **A-BE-01 (تجزئة اعتماد الجهاز):** يُخزَّن `deviceToken` في جدول `device_credentials` بشكل مجزأ (`token_hash`) ولا يُخزَّن كنص صريح في قاعدة البيانات.
- **A-BE-02 (تنفيذ المهام المجدولة):** يُفترض استخدام مجدول مهام خفيف متكامل مع نشر FastAPI (أو مهام مجدولة في البيئة التشغيلية حسب `infra-plan.md`) لتشغيل وظيفتي التقارير الدورية وكشف `stale` دون إضافة وسطاء رسائل معقدة غير مطلوبة في MVP.
- **A-BE-03 (تخزين قيود التفويض في Backend):** يحتفظ Backend بجدولي `diagnostic_tasks` و`device_link_requests` وكياني `chat_sessions`/`chat_messages` كامتداد مشروع لقابلية المراجعة المذكورة في القسم 9 من `Cahier_charge.md` لتنفيذ `api-contract.md` بالكامل.
