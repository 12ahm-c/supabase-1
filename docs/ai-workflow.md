# فني حاسوب ذكي — سير عمل وكلاء الذكاء الاصطناعي (AI Workflow)

**الإصدار:** 1.0 (MVP)  
**الوثائق المرجعية العليا (Source of Truth):**
1. **الهيكل والتنظيم:** `Cahier_charge.md` (الإصدار 1.1)
2. **المحتوى الفعلي:** `ressources/` (عند توفره — وبانتظار تغذيته تخضع المهام لبوابات التحقق المحددة أدناه)
3. **مواصفات المشروع المعتمدة (`new files/`):**
   - `architecture.md`
   - `api-contract.md`
   - `backend-plan.md`
   - `frontend-plan.md`
   - `infra-plan.md`
   - `master-plan.md`

تحدد هذه الوثيقة قواعد التشغيل الصارمة لاستخدام **AI Agents** في تنفيذ مشروع **فني حاسوب ذكي** بأسلوب تدريجي آمن يعتمد على العقد أولاً (`Contract-First`)، ويمنع الهلوسة أو إضافة ميزات غير مطلوبة أو اختراع محتوى فعلي أو تجاوز قيود الأمان.

---

## فهرس المحتويات

1. الغرض وتدفق العمل العام
2. أدوار الوكلاء وتوزيع المهام (Agent Roles & Task Assignment)
3. تحميل السياق والملفات المطلوبة لكل نوع مهمة (Context Loading Matrix)
4. تسلسل التنفيذ وبوابات الاعتماد البشري والتحقق (Sequence & Gates)
5. قواعد وكيل التنفيذ (`Build Agent`) وقيوده الصارمة
6. سير عمل المراجعة والتحقق والأمان (`Verification & Security Review`)
7. قواعد منع الهلوسة، منع اختراع المحتوى، ومنع الميزات غير المصرح بها
8. التحكم في التغييرات، معالجة الأخطاء، التصعيد، والتراجع (Change Control & Rollback)
9. قوالب الأوامر المعتمدة (Prompt Templates)

---

## 1. الغرض وتدفق العمل العام

يعمل وكلاء الذكاء الاصطناعي ضمن حلقة منضبطة تبدأ بالتحقق من المراجع وتنتهي بمراجعة أمان وتوافق مستقلة قبل قبول أي مخرج:

```text
[Orchestrator] ──► [Context & Gate Check] ──► [Build Agent] ──► [Verification/Security Agent] ──► [Human Approval / Merge]
```

- **المرجعية الوحيدة:** ملفات `new files/` مع `Cahier_charge.md` و`ressources/` (عند توفره) هي المصدر الأعلى للحقيقة. ملفات `principales files/` هي مراجع منهجية تاريخية فقط ولا تُقرأ لاستخلاص متطلبات أو تقنيات أو قواعد عمل.

---

## 2. أدوار الوكلاء وتوزيع المهام (Agent Roles & Task Assignment)

| الدور | المسؤوليات | الصلاحيات / القيود |
|---|---|---|
| **Orchestrator (المنسّق)** | يقرأ `master-plan.md` والمواصفات، يحدد المرحلة (1–6)، يصنف المهمة، يتحقق من التبعيات والبوابات، يحدد الملفات المسموحة والممنوعة، ويصعّد أي تغيير حساس للبشر | لا يعدّل كود التطبيق مباشرةً قبل تحديد النطاق؛ لا يفتح المرحلة `N+1` قبل توقيع بوابة المرحلة `N` |
| **Build Agent (وكيل التنفيذ)** | ينفذ شريحة واحدة معتمدة ضمن `backend/` أو `frontend/` أو `agent/` أو `supabase/migrations/` أو التوثيق وفق العقد والخطة | يلتزم تماماً بـ `api-contract.md` والملفات المسموحة فقط؛ يتوقف فوراً إذا احتاج ملفاً أو حقلاً خارج النطاق |
| **Verification & Security Agent (وكيل التحقق والأمان)** | مراجعة **للقراءة فقط (Read-Only)** قبل الإغلاق: يفحص التوافق مع `Cahier_charge.md`، وعدم اختراع محتوى `ressources/`، والـ RLS، وقيود AI، والموافقة الصريحة، والاختبارات | لا يكتب أو يعيد كتابة الكود إلا بتكليف مستقل؛ يرفع تقريراً مرتباً بالشدة مع حكم صريح |
| **Human Reviewer / Product Owner (المراجع البشري)** | يعتمد بوابة المحتوى (`Content Gate`)، وبوابة الأمان لقائمة الإصلاحات المختبرة (`Safety Gate`)، وتغييرات العقد/المخطط، والترقية من Staging إلى Production | السلطة النهائية للقرارات غير المحسومة في القسم 16 من `Cahier_charge.md` |

---

## 3. تحميل السياق والملفات المطلوبة لكل نوع مهمة (Context Loading Matrix)

قبل بدء أي مهمة، يلتزم المنسّق ووكيل التنفيذ بقراءة المصادر المحددة لكل تصنيف مهمة:

| نوع المهمة (`Task Type`) | متى يُقرأ `Cahier_charge.md` | متى تُقرأ `ressources/` | ملفات `new files/` المطلوبة |
|---|---|---|---|
| `auth` (الحساب والدخول) | `FR-01`، `7.1`، `10.1 (1)` | غير مطلوب | `architecture.md`، `api-contract.md` (§3)، `backend-plan.md` / `frontend-plan.md` (المرحلة 1)، `master-plan.md` |
| `devices` (ربط Windows 11 و`device_credentials`) | `FR-02`، `FR-11`، `5.1`، `7.1`، `7.2`، `10.1 (2,11)` | غير مطلوب (الرسالة الإلزامية في `Cahier_charge.md` 5.1) | `architecture.md`، `api-contract.md` (§4)، `backend-plan.md` / `frontend-plan.md`، `master-plan.md` |
| `agent_sync` (مراقبة Windows 11 وطابور SQLite والمزامنة) | `FR-03`، `FR-10`، `5.2`، `8.1`، `8.2`، `10.2`، `16` | **مطلوب عند توفره** لتحديد `Event IDs` المعتمدة وحدود جمع البرامج | `architecture.md` (§6.2, §7.2, §9)، `api-contract.md` (§6)، `backend-plan.md` (§7.2, §9)، `infra-plan.md` (§4.3, §6)، `master-plan.md` |
| `dashboard_metrics` (لوحة التحكم وتفاصيل المؤشرات) | `FR-03`، `FR-08`، `8.3`، `10.1 (3,4)`، `14` | غير مطلوب (الأسماء والمؤشرات من `FR-03`) | `architecture.md` (§6.1)، `api-contract.md` (§5)، `backend-plan.md` / `frontend-plan.md`، `master-plan.md` |
| `history` (سجل الأعطال والإصلاحات والبرامج والتحديثات) | `FR-07`، `7.3`، `10.1 (8,9)` | **مطلوب عند توفره** لنطاق جمع البرامج | `api-contract.md` (§10)، `backend-plan.md` / `frontend-plan.md`، `master-plan.md` |
| `reports_notifications` (التقارير الدورية والتنبيهات) | `FR-09`، `10.1 (10)` | غير مطلوب | `api-contract.md` (§11)، `backend-plan.md` (§7.6)، `frontend-plan.md`، `infra-plan.md` (§5.1)، `master-plan.md` |
| `privacy` (نطاق الجمع، إبطال الاعتماد، حذف البيانات) | `7.4`، `10.1 (11)`، `16` | غير مطلوب | `api-contract.md` (§4.4–4.5, §12)، `backend-plan.md`، `frontend-plan.md`، `master-plan.md` |
| `diagnostics_kb` (التشخيص الهجين وقاعدة المعرفة) | `FR-04`، `FR-11`، `8.3`، `10.1 (6)`، `11`، `16` | **إلزامي** لمقالات `knowledge_articles` وقواعد الفحص `checkKey` | `architecture.md` (§10)، `api-contract.md` (§6.3–6.4, §7)، `backend-plan.md`، `frontend-plan.md`، `master-plan.md` |
| `chat` (المحادثة مع الفني الذكي) | `3.2`، `FR-05`، `FR-11`، `10.1 (5)` | **مطلوب عند توفره** لأسلوب ورسائل الخبير/المعرفة | `architecture.md` (§10)، `api-contract.md` (§8)، `backend-plan.md`، `frontend-plan.md`، `master-plan.md` |
| `repairs` (الإصلاح الموجّه والموافقة والتحقق) | `FR-06`، `7.2`، `7.3`، `8.1`، `8.3`، `10.1 (7)`، `11`، `16` | **إلزامي** لقائمة الإصلاحات المعتمدة والمختبرة `actionKey` ومخاطرها | `architecture.md` (§10, §11)، `api-contract.md` (§6.3, §9)، `backend-plan.md`، `frontend-plan.md`، `master-plan.md` |
| `infra_ci` (البيئات، الأسرار، المجدول، التغليف، النسخ) | `4`، `7.1`، `8.1`، `13`، `15` | غير مطلوب | `infra-plan.md`، `backend-plan.md`، `frontend-plan.md`، `master-plan.md` |

---

## 4. تسلسل التنفيذ وبوابات الاعتماد البشري والتحقق (Sequence & Gates)

### 4.1 التسلسل الإلزامي للمراحل (`master-plan.md`)
1. لا يجوز للـ Orchestrator تكليف أي مهمة من المرحلة `N+1` قبل اجتياز **بوابة الدمج (Phase Handshake Gate)** للمرحلة `N` ونجاح اختبارات التكامل والعقد.
2. تُنفَّذ كل مهمة وفق الترتيب:
   `قراءة المراجع المطلوبة` ← `تحديد النطاق والملفات المسموحة` ← `التنفيذ في Build Agent` ← `تشغيل الاختبارات` ← `مراجعة Verification/Security Agent` ← `اعتماد الإغلاق`.

### 4.2 نقاط الموافقة البشرية وبوابات التحقق (Validation Gates & Human Approvals)

| البوابة | متى تُطلب | شرط العبور |
|---|---|---|
| **بوابة العقد والمخطط** | قبل تعديل `api-contract.md` أو جداول PostgreSQL/RLS | موافقة بشرية + تحديث الوثائق المرجعية في `new files/` |
| **بوابة المحتوى (`Content Gate`)** | قبل تشغيل أو اعتماد المرحلة 4 فعلياً | توفر المحتوى الفعلي المعتمد في `ressources/` (مقالات `knowledge_articles`، `checkKey`، `Event IDs`) |
| **بوابة الأمان (`Safety Gate` — القسم 16)** | قبل إدراج أي إصلاح في المرحلة 5 | اختبار كل وظيفة إصلاح في بيئة مناسبة واعتمادها بشرياً ضمن `Predefined Repair Catalog` |
| **بوابة الإطلاق للإنتاج** | قبل الترقية من Staging إلى Production (`master-plan.md` المرحلة 6) | اجتياز الـ 23 معيار قبول في `Cahier_charge.md` القسم 12 + مراجعة `infra-plan.md` + موافقة بشرية صريحة |

---

## 5. قواعد وكيل التنفيذ (`Build Agent`) وقيوده الصارمة

### 5.1 ما يجب على Build Agent فعله دائماً
1. قراءة `master-plan.md` والوثائق المحددة في جدول القسم 3 لنوع المهمة.
2. إعادة صياغة نطاق المهمة، رقم المرحلة (1–6)، وقائمة الملفات المخطط تعديلها **قبل** كتابة أي سطر كود.
3. الالتزام التام بـ `new files/api-contract.md` (المسارات الـ 38، غلاف `{ success, data, error, meta }`، رموز الأخطاء في الملحق ب، معرفات `UUID v4`، طوابع `ISO 8601 UTC`).
4. إبقاء منطق العمل في `service.py` (Backend) وإبقاء الموجهات رفيعة، واستخدام `apiClient` المركزي في Frontend (ممنوع `fetch` المشتت وممنوع استدعاء `/agent/*` من الويب).
5. إضافة أو تحديث اختبارات الوحدة والتكامل عند تعديل أي منطق حرج (Auth، RLS، Sync Idempotency، Diagnostics، Repair Approval).
6. التوقف فوراً والتصعيد للـ Orchestrator إذا اكتشف نقصاً في العقد أو تعارضاً أو حاجة لتعديل ملف خارج قائمة الملفات المسموحة.

### 5.2 المحظورات المطلقة على Build Agent
- **ممنوع اختراع متطلبات أو ميزات:** لا تضف تعدد الأجهزة، دعم Linux/macOS، تطبيق هاتف أصلي، تحليل سلوك المستخدم، تصدير بيانات، Redis، Socket.IO، أو أدوار Admin/Employee.
- **ممنوع اختراع محتوى فعلي:** لا تؤلف مقالات معرفة، ولا أكواد أحداث Windows، ولا وظائف إصلاح جديدة، ولا قيماً رقمية لفترات القياس أو عتبات `stale` أو مدة الاحتفاظ خارج ما يرد في `ressources/` أو يُعتمد صراحةً.
- **ممنوع تجاوز قيود AI والأمان:** لا تضع `OPENAI_API_KEY` أو `SUPABASE_SERVICE_ROLE_KEY` في `frontend/` أو `agent/`؛ لا تسمح لـ OpenAI بإصدار أوامر PowerShell أو أوامر نظام حرة؛ لا تنفذ أي إصلاح دون `repair_approvals` صريحة ومعرف `executionId` فريد.
- **ممنوع خلط المراحل أو نسخ `principales files/`:** لا تنقل أي كود أو أسماء كيانات أو قواعد من المشروع السابق (`ShopManager`)؛ ولا تدمج ميزات مرحلة لاحقة دون تكليف صريح.

---

## 6. سير عمل المراجعة والتحقق والأمان (`Verification & Security Review`)

يعمل وكيل المراجعة والتحقق بوضع **القراءة فقط** بعد كل شريحة تنفيذية (وإلزامياً قبل إغلاق أي مرحلة)، ويفحص البنود التالية:

1. **حدود النطاق والمرحلة (`Scope Drift`):** التحقق من عدم تعديل ملفات خارج النطاق المسموح وعدم تجاوز حدود المرحلة الحالية في `master-plan.md`.
2. **التوافق مع العقد (`API Contract`):** مطابقة كل endpoint وDTO ورمز خطأ مع `new files/api-contract.md`.
3. **الأمان والعزل (`RLS & Auth`):**
   - التحقق من ملكية `device_id` للمستخدم في FastAPI ووجود سياسات RLS صحيحة في PostgreSQL.
   - فصل `device_credentials` (تخزين `token_hash` في الخادم وDPAPI في Windows 11) ومنع تخزين كلمة مرور المستخدم في Agent.
   - خلو حزم Frontend (`VITE_*`) وAgent وسجلات التشغيل من أي أسرار.
4. **أمان التشخيص والإصلاح (`AI & Assisted Repair Guardrails`):**
   - فصل محرك القواعد عن مزود AI، وعدم وجود أي مسار يمرر مخرج OpenAI مباشرة للتنفيذ على Windows.
   - التحقق من `acknowledgedRisks: true` قبل الموافقة، وتسجيل سجل التدقيق الكامل (`7.3`)، و`Idempotency` التنفيذ (`409 INVALID_STATE` / `409 DUPLICATE_EXECUTION`)، وإعادة الفحص بعد الإصلاح.
5. **المراقبة والانقطاع وصدق البيانات (`Offline & Honesty`):**
   - حفظ `occurredAt` الأصلي ومنع تكرار الدفعات (`batchId` / `clientRecordId`) في `sync_queue`.
   - عرض `null` + `"unavailable"` للحساسات غير المقروءة، وعرض شارة `offline` / `stale` وعدم عرض البيانات القديمة كحية، وعرض النص الإلزامي عند عدم ربط جهاز.
6. **عدم اختراع المحتوى أو تسرب المشروع السابق:** التأكد من خلو الكود من أي محتوى غير مسند إلى `ressources/` أو `Cahier_charge.md`، ومن عدم وجود آثار لـ `ShopManager`.
7. **تغطية الاختبارات:** التحقق من وجود اختبارات سلبية وإيجابية للمسار المعدَّل.

**صيغة مخرجات وكيل التحقق:**
1. النتائج مرتبة حسب الخطورة (`Critical / High → Medium → Low`) مع ذكر الملف والسطر.
2. الأسئلة المفتوحة (`Open Questions`) أو حالات عدم اليقين.
3. ملخص المخاطر المتبقية والحكم النهائي (`PASS` / `PASS WITH NOTES` / `FAIL`).

---

## 7. قواعد منع الهلوسة، منع اختراع المحتوى، ومنع الميزات غير المصرح بها

عند مواجهة أي معلومة غير موجودة أو غير محسومة أثناء التنفيذ:

1. **البحث أولاً في المراجع بالترتيب الهرمي:**
   - `Cahier_charge.md` (الهيكل والتنظيم والأدوار والتدفقات والقيود).
   - `ressources/` (المحتوى الفعلي: الفحوصات، `Event IDs`، مقالات المعرفة، الإصلاحات المعتمدة، نصوص الخبير).
   - `new files/` (القرارات المعمارية والعقود والخطط).
2. **التحقق من وجود المعلومة قبل استخدامها:**
   - قبل استخدام أي Endpoint أو حقل DTO أو رمز خطأ ← تحقق من وجوده في `api-contract.md`.
   - قبل استخدام أي جدول أو عمود أو سياسة RLS ← تحقق من وجوده في `backend-plan.md`.
   - قبل إدراج أي فحص تشخيصي أو إصلاح أو مقال معرفة ← تحقق من وجوده في `ressources/`.
3. **إذا لم توجد المعلومة:**
   - **لا تخترعها** كحقيقة أو متطلب مؤكد، ولا تبنِ عليها قواعد عمل.
   - سجّلها كـ **Open Question** وتوقّف للتصعيد إلى المنسّق/المراجع البشري.
   - إذا اضطررت لافتراض تقني موضعي غير محتوائي لاستمرار البناء الهيكلي، وثّقه صراحةً كـ **Assumption** دون تحويله إلى Requirement، وتأكد من عدم كسره لأي قيد في `Cahier_charge.md`.

---

## 8. التحكم في التغييرات، معالجة الأخطاء، التصعيد، والتراجع (Change Control & Rollback)

### 8.1 قواعد حجم المهام والدمج (`Task / PR Size`)
- مهمة واحدة = شريحة وظيفية محددة من المرحلة الحالية في `master-plan.md` (مثلاً: وحدة `auth` في Backend، أو الشاشة 3 في Frontend، أو جامع `metrics.py` في Agent).
- تغييرات العقد (`api-contract.md`) أو مخطط SQL/RLS تُفصل في تغيير مستقل يوافق عليه المنسّق والبشر قبل تنفيذ الكود المعتمد عليه.
- لا يُخلط تنسيق الكود الواسع أو إعادة الهيكلة غير المطلوبة مع إصلاحات أو ميزات جديدة.

### 8.2 قواعد التصعيد الفوري (Critical Escalation Triggers)
يجب التوقف والتصعيد فوراً إلى Orchestrator والمراجع البشري إذا مسّت المهمة أياً مما يلي:
- تعديل مسار أو حمولة أو رمز خطأ في `api-contract.md`.
- تعديل جداول PostgreSQL أو الفهارس أو سياسات RLS أو قيد الجهاز الواحد.
- تغيير آلية المصادقة أو `device_credentials` أو صلاحيات Windows Agent (مبدأ أقل الصلاحيات).
- إضافة أو تعديل أي إجراء في `Predefined Repair Catalog` أو `Predefined Check Catalog`.
- تعديل ضوابط `openai_adapter.py` أو تمرير سياق جديد لـ OpenAI API.
- إضافة متغيرات بيئة، أسرار، اعتماديات جديدة، أو تعديل إعدادات النشر والمجدول.

### 8.3 معالجة الأخطاء والتراجع (Error Handling & Rollback)
- عند فشل اختبار العقد أو RLS أو اكتشاف خرق أمان في Review: يُرفض الدمج فوراً، ويُعاد التكليف للـ Build Agent بتحديد الخلل الدقيق، ثم يُعاد التحقق من الصفر.
- عند الحاجة للتراجع بعد النشر:
  - **Backend/Frontend:** إعادة نشر الإصدار السابق المتطابق مع العقد، أو تعطيل نقاط التشخيص/الإصلاح عبر تهيئة آمنة مع إبقاء المراقبة والسجل عاملين.
  - **Database:** تنفيذ سكربت التراجع المرافق للـ Migration أو الاستعادة من النسخة الاحتياطية اليومية لـ Supabase.
  - **Windows 11 Agent:** إبطال `device_credentials` عند الخطر أو إيقاف توزيع النسخة الجديدة والعودة للإصدار المستقر.

---

## 9. قوالب الأوامر المعتمدة (Prompt Templates)

### 9.1 قالب تكليف وكيل التنفيذ (`Build Task`)

```md
Task: <اسم المهمة المحدد>
Master Plan Stage: <1–6>
Type: <auth | devices | agent_sync | dashboard_metrics | history | reports_notifications | privacy | diagnostics_kb | chat | repairs | infra_ci>

Read first:
- Cahier_charge.md (الأقسام ذات الصلة بالهيكل والقيود)
- ressources/ (مطلوب للأنواع: diagnostics_kb, repairs, chat, agent_sync — إذا كان مفقوداً توقف عند البوابة)
- new files/master-plan.md (المرحلة الحالية ومعايير الاكتمال)
- new files/architecture.md (القسم المعني)
- new files/api-contract.md (نقاط النهاية المعنية)
- new files/backend-plan.md و/أو new files/frontend-plan.md و/أو new files/infra-plan.md

Scope:
- <وصف دقيق للنقاط النهاية / الشاشات / وحدات Agent المطلوبة في هذه الشريحة فقط>

Allowed files:
- <قائمة المسارات المسموح بتعديلها>

Forbidden files:
- <المسارات المحظور لمسها + principales files/>

Strict Rules:
- لا تغيير على API Contract أو SQL/RLS أو متغيرات البيئة دون موافقة صريحة.
- ممنوع اختراع محتوى فعلي غير موجود في ressources/ أو Cahier_charge.md.
- ممنوع أوامر PowerShell الحرة أو تسريب أسرار الخادم إلى frontend/ أو agent/.
- توقف وصعّد فوراً إذا اتسع النطاق.

Before editing:
- أعد صياغة النطاق والمرحلة.
- اسرد قائمة الملفات المخطط تعديلها.

Acceptance criteria:
- <بنود التحقق والاختبارات ومعيار القبول المرتبط من القسم 12 في Cahier_charge.md>
```

### 9.2 قالب تكليف وكيل التحقق والأمان (`Verification / Security Review Task`)

```md
Review this change as READ-ONLY (do not modify code).
Reference: Agents.md, Cahier_charge.md, ressources/ (if present), and new files/*.
Focus:
1. Scope drift vs Master Plan stage and allowed files.
2. Exact compliance with new files/api-contract.md (38 endpoints, envelope, error codes).
3. Tenant isolation (Supabase RLS + device ownership + Windows 11 single-device rule) and secret isolation.
4. AI guardrails (no free OS/PowerShell commands, confidence & checked/unchecked disclosure).
5. Assisted repair safety (Predefined Repair Catalog only, explicit repair_approvals + acknowledgedRisks, executionId idempotency, post-repair verification).
6. Offline sync integrity (occurredAt preserved, deduplication) and data honesty (stale/offline banners, unavailable sensors).
7. Zero fabricated content outside ressources/ and zero leakage from principales files/.
8. Test coverage for positive, negative, offline, and isolation cases.

Output:
- Findings ordered by severity (Critical/High → Medium → Low) with file/line references.
- Open questions / missing ressources/ blockers.
- Residual risks and explicit verdict (PASS / PASS WITH NOTES / FAIL).
```
