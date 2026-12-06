# فني حاسوب ذكي — عقد واجهة البرمجة (API Contract)

**المواصفات:** التواصل بين (Web App ↔ FastAPI Backend) و (Python Agent ↔ FastAPI Backend)  
**الوثائق المرجعية:** `Cahier_charge.md` (الإصدار 1.1) و `new files/architecture.md` (الإصدار 1.0)  
**الإصدار:** 1.0 — MVP  

تُعد هذه الوثيقة المصدر المعتمد (Source of Truth) لبنية الطلبات والاستجابات والأخطاء والصلاحيات لجميع نقاط النهاية (Endpoints) في النظام. يجب أن تلتزم خطتا `backend-plan.md` و `frontend-plan.md` بهذا العقد بالكامل.

---

## فهرس المحتويات

1. الاتفاقيات العامة (Conventions)
2. خريطة ربط الشاشات والـ Agent بنقاط النهاية
3. المصادقة والحساب (`Auth`) — 5 نقاط نهاية
4. الأجهزة والربط (`Devices & Linking`) — 5 نقاط نهاية
5. لوحة التحكم والمؤشرات (`Dashboard & Metrics`) — 3 نقاط نهاية
6. اتصال الـ Agent والمزامنة (`Agent Sync & Tasks`) — 4 نقاط نهاية
7. التشخيص الهجين وقاعدة المعرفة (`Diagnostics & Knowledge Base`) — 4 نقاط نهاية
8. المحادثة مع الفني الذكي (`Technician Chat`) — 4 نقاط نهاية
9. الإصلاح الموجّه والموافقة (`Assisted Repairs`) — 4 نقاط نهاية
10. ذاكرة الحاسوب والسجلات (`Device History`) — نقطتا نهاية
11. التقارير والإشعارات (`Reports & Notifications`) — 5 نقاط نهاية
12. الخصوصية ونطاق الجمع (`Privacy`) — نقطتا نهاية
13. الملحق أ — نماذج البيانات المشتركة (Shared DTOs)
14. الملحق ب — رموز الأخطاء القياسية (Error Codes)
15. الملحق ج — الافتراضات والأسئلة المفتوحة الخاصة بالـ API

**الإجمالي:** 38 نقطة نهاية REST (32 لتطبيق الويب + 6 للـ Python Agent).

---

## 1. الاتفاقيات العامة (Conventions)

### 1.1 عنوان الأساس والإصدار (Base URL & Versioning)

```text
Production : https://api.<domain>/v1
Staging    : https://api.staging.<domain>/v1
Local      : http://localhost:8000/v1
```

جميع الاتصالات في بيئتي الاختبار والإنتاج تُلزم باستخدام **HTTPS/TLS** (`Cahier_charge.md` — القسم 7.1).

### 1.2 المصادقة والفاعلون (Authentication & Actors)

يوجد نوعان من رموز المصادقة، مع فصل تام بينهما:

1. **رمز المستخدم (`User Bearer`)** — لتطبيق الويب (React + Vite + PWA):
   ```http
   Authorization: Bearer <userAccessToken>
   ```
   - يعتمد على البريد الإلكتروني وكلمة المرور عبر Supabase Auth (رموز JWT قصيرة العمر مع تجديد وإلغاء).
   - الفاعل البشري في MVP هو دور موحد واحد (`user` — مالك الحاسوب).
   - عند استلام `401` برمز `TOKEN_EXPIRED`، يستدعي تطبيق الويب `POST /auth/refresh` ويعيد المحاولة مرة واحدة.

2. **اعتماد الجهاز (`Agent Bearer`)** — لبرنامج Python Agent على Windows 11 فقط:
   ```http
   Authorization: Bearer <deviceToken>
   X-Device-Id: <deviceUuid>
   ```
   - اعتماد مستقل (`device_credentials`) منفصل تماماً عن كلمة مرور المستخدم، وقابل للإبطال الفوري (`FR-02`, `7.1`).
   - لا يملك Agent صلاحية الوصول إلى نقاط نهاية المستخدم البشري أو بيانات أي حساب آخر.

3. **عام (`Public`)** — لا يتطلب رمز Bearer (التسجيل، تسجيل الدخول، تجديد الرمز، وإتمام الربط الأولي عبر رمز الربط المؤقت).

### 1.3 غلاف الاستجابة القياسي (Standard Response Envelope)

جميع الاستجابات (نجاحاً أو فشلاً، باستثناء `204 No Content`) تتبع البنية الموحدة التالية:

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": null
}
```

عند الخطأ:

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "ERROR_CODE",
    "message": "وصف واضح للمشكلة بالعربية أو الإنجليزية",
    "fields": {
      "fieldName": "سبب فشل التحقق"
    }
  },
  "meta": null
}
```

في القوائم المرقمة (Paginated Lists)، يحتوي `meta` على:

```json
{
  "page": 1,
  "limit": 20,
  "total": 120
}
```

### 1.4 رموز حالة HTTP (HTTP Status Codes)

| الرمز | المعنى | الاستخدام |
|---|---|---|
| `200` | OK | نجاح القراءة أو التحديث أو تنفيذ القرار |
| `201` | Created | نجاح إنشاء مورد جديد (حساب، طلب ربط، جلسة، رسالة) |
| `202` | Accepted | قُبل الطلب وأُدرج في الانتظار (مثل طلب فحص والجهاز غير متصل) |
| `204` | No Content | نجاح الحذف أو الخروج دون محتوى في الجسم |
| `400` | Validation Error | خطأ في بنية الطلب أو المعاملات |
| `401` | Unauthenticated | الرمز مفقود أو منتهي أو غير صالح أو مُبطل |
| `403` | Forbidden | المصادقة ناجحة لكن الحساب/الجهاز لا يملك الصلاحية أو لم يوافق |
| `404` | Not Found | المورد غير موجود (أو غير مملوك للمستخدم لضمان العزل) |
| `409` | Conflict | تعارض حالة (مثل ربط جهاز ثانٍ في MVP، تكرار بريد، أو قرار مسبق على إصلاح) |
| `422` | Unprocessable Entity | خطأ دلالي في منطق العمل (مثل نظام تشغيل غير Windows 11، أو إجراء غير مدرج في القائمة المعتمدة) |
| `503` | Service Unavailable | تعذر خدمة سحابية لازمة للتشخيص (مثل OpenAI API) دون التأثير على استقبال المراقبة |
| `500` | Internal Error | خطأ خادم داخلي غير متوقع |

### 1.5 الترقيم والترتيب والفلاتر (Pagination, Sorting & Filtering)
- الترقيم المعتمد: `?page=1&limit=20` (الافتراضي `limit=20`، الحد الأقصى `limit=100`).
- كافة الطوابع الزمنية بصيغة ISO 8601 UTC (`"2026-12-04T12:00:00.000Z"`).
- المعرّفات (`id`) بصيغة `UUID v4` متوافقة مع PostgreSQL/Supabase.
- القيم الفيزيائية غير القابلة للقراءة الموثوقة (مثل الحرارة أو البطارية على جهاز مكتبي) تُعاد كـ `null` مع حقل حالة صريح `availability: "unavailable"` ولا تُختلق أبداً (`FR-03`, القسم 14).

### 1.6 الترويسة القياسية لكل نقطة نهاية
```text
### METHOD /path
**Auth:** Public | User Bearer | Agent Bearer | **Actor:** user | agent
```

---

## 2. خريطة ربط الشاشات والـ Agent بنقاط النهاية

| الشاشة / المكوّن (`Cahier_charge.md` القسم 10) | نقاط النهاية المرتبطة |
|---|---|
| 1. صفحة إنشاء الحساب وتسجيل الدخول | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| 2. صفحة ربط الحاسوب | `GET /devices/current`, `POST /devices/link-requests`, `POST /agent/link/complete` (من Agent) |
| 3. لوحة التحكم الرئيسية | `GET /dashboard` |
| 4. صفحة تفاصيل مؤشرات الجهاز | `GET /metrics/latest`, `GET /metrics/history` |
| 5. صفحة المحادثة مع الفني | `GET /chat/sessions`, `POST /chat/sessions`, `GET /chat/sessions/:id/messages`, `POST /chat/sessions/:id/messages` |
| 6. صفحة التشخيصات والمشكلات | `POST /diagnostics/sessions`, `GET /diagnostics/sessions`, `GET /diagnostics/sessions/:id`, `GET /knowledge-articles/:id` |
| 7. صفحة تفاصيل الإصلاح والموافقة عليه | `GET /repairs/proposals`, `GET /repairs/proposals/:id`, `POST /repairs/proposals/:id/decision` |
| 8. سجل الأعطال والإصلاحات | `GET /history/faults-repairs` |
| 9. سجل البرامج والتحديثات | `GET /history/software-updates` |
| 10. صفحة التقارير والإشعارات | `GET /reports`, `GET /reports/:id`, `GET /notifications`, `PATCH /notifications/:id/read`, `PATCH /notifications/read-all` |
| 11. إعدادات الحساب والجهاز والخصوصية | `GET /devices/current`, `DELETE /devices/current`, `POST /devices/current/credentials/revoke`, `GET /privacy/collection-scope`, `DELETE /privacy/device-data` |
| وحدات Python Agent (Windows 11) | `POST /agent/link/complete`, `POST /agent/heartbeat`, `POST /agent/sync/batch`, `GET /agent/tasks/pending`, `POST /agent/tasks/:taskId/diagnostic-result`, `POST /agent/repairs/:executionId/result` |

---

## 3. المصادقة والحساب (`Auth`)

### 3.1 `POST /auth/register`
**Auth:** Public | **Actor:** user  
**الوصف:** إنشاء حساب جديد بالبريد الإلكتروني وكلمة المرور (`FR-01`) وإنشاء سجل في `profiles`.

**Request body:**
```json
{
  "email": "user@example.com",
  "password": "string (required, min 8 chars)",
  "fullName": "string (optional, max 100)"
}
```

**Success response (`201`):**
```json
{
  "success": true,
  "data": {
    "user": { /* Profile DTO — see Appendix A */ },
    "linkedDevice": null,
    "accessToken": "eyJhbGciOi...",
    "refreshToken": "rt_...",
    "accessTokenExpiresAt": "2026-12-04T13:00:00.000Z"
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `400 VALIDATION_ERROR`: بريد إلكتروني غير صالح أو كلمة مرور ضعيفة.
- `409 DUPLICATE`: البريد الإلكتروني مسجل مسبقاً.

---

### 3.2 `POST /auth/login`
**Auth:** Public | **Actor:** user  
**الوصف:** تسجيل الدخول بالبريد الإلكتروني وكلمة المرور وإرجاع حالة الجهاز المرتبط (إن وُجد).

**Request body:**
```json
{
  "email": "user@example.com",
  "password": "string (required)"
}
```

**Success response (`200`):** نفس بنية `POST /auth/register` مع `linkedDevice` (`DeviceSummary DTO | null`).

**Errors:**
- `401 AUTH_REQUIRED`: البريد الإلكتروني أو كلمة المرور غير صحيحة.

---

### 3.3 `POST /auth/refresh`
**Auth:** Public | **Actor:** user  
**الوصف:** تجديد `accessToken` قصير العمر باستخدام `refreshToken` صالح (`7.1`).

**Request body:**
```json
{
  "refreshToken": "string (required)"
}
```

**Success response (`200`):** رموز جديدة (`accessToken`, `refreshToken`, `accessTokenExpiresAt`).

**Errors:**
- `401 TOKEN_INVALID`: رمز التجديد منتهي أو مُبطل.

---

### 3.4 `POST /auth/logout`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** تسجيل الخروج وإبطال جلسة المستخدم الحالية (`FR-01`, `7.1`).

**Request body:** فارغ.  
**Success response (`204`):** بدون جسم.

---

### 3.5 `GET /auth/me`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب بيانات المستخدم المصادَق عليه وحالة ربط حاسوبه.

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "user": { /* Profile DTO */ },
    "linkedDevice": { /* DeviceSummary DTO | null */ }
  },
  "error": null,
  "meta": null
}
```

---

## 4. الأجهزة والربط (`Devices & Linking`)

تُطبّق هذه المجموعة قيد **حاسوب Windows 11 واحد لكل حساب في MVP** والموافقة الصريحة وفصل اعتماد Agent (`FR-02`, `FR-11`, `5.1`, `7.1`).

### 4.1 `GET /devices/current`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب تفاصيل الحاسوب المرتبط بالحساب الحالي، أو حالة عدم وجود حاسوب مرتبط مع الرسالة الإلزامية من `Cahier_charge.md` (`5.1`, `FR-11`).

**Success response (`200` — عند وجود جهاز مرتبط):**
```json
{
  "success": true,
  "data": {
    "hasLinkedDevice": true,
    "device": { /* Device DTO */ },
    "unlinkedNotice": null
  },
  "error": null,
  "meta": null
}
```

**Success response (`200` — عند عدم وجود جهاز مرتبط):**
```json
{
  "success": true,
  "data": {
    "hasLinkedDevice": false,
    "device": null,
    "unlinkedNotice": "لم تربط حاسوبك بعد. افتح التطبيق من حاسوب Windows وثبّت مساعد الفني الذكي لبدء استخدام خدمات التشخيص"
  },
  "error": null,
  "meta": null
}
```

---

### 4.2 `POST /devices/link-requests`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** بدء طلب ربط حاسوب من تطبيق الويب على Windows وتوليد رمز ربط مؤقت قصير العمر، بعد تأكيد المستخدم لموافقته المبدئية.

**Request body:**
```json
{
  "userConsentConfirmed": true
}
```

**Success response (`201`):**
```json
{
  "success": true,
  "data": {
    "linkingCode": "XXXX-XXXX",
    "expiresAt": "2026-12-04T12:15:00.000Z",
    "dataCollectionSummary": [
      "قياسات الأداء الدورية (CPU، RAM، التخزين، البطارية، الحرارة عند توفرها)",
      "أحداث Windows وسجلات الأخطاء ذات الصلة",
      "البرامج المثبتة أو المحذوفة وتحديثات النظام والتعريفات ضمن النطاق المعتمد"
    ]
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `400 VALIDATION_ERROR`: `userConsentConfirmed` ليس `true`.
- `409 DEVICE_LIMIT_REACHED`: الحساب مرتبط مسبقاً بحاسوب نشط (حد MVP هو جهاز واحد؛ يجب إلغاء الربط أولاً).

---

### 4.3 `POST /agent/link/complete`
**Auth:** Public (يتحقق من `linkingCode` المؤقت) | **Actor:** agent  
**الوصف:** يستدعيها Python Agent على Windows 11 بعد موافقة المستخدم الصريحة في واجهة الإعداد الأولية للـ Agent، لتأكيد الربط وإصدار اعتماد جهاز مستقل (`device_credentials`).

**Request body:**
```json
{
  "linkingCode": "XXXX-XXXX",
  "explicitConsentAccepted": true,
  "deviceInfo": {
    "deviceName": "DESKTOP-HOME",
    "osName": "Windows 11",
    "osVersion": "24H2",
    "architecture": "x64",
    "agentVersion": "1.0.0"
  }
}
```

**Success response (`201`):**
```json
{
  "success": true,
  "data": {
    "deviceId": "uuid",
    "credentialId": "uuid",
    "deviceToken": "dev_tok_...",
    "tokenExpiresAt": "2027-01-04T12:00:00.000Z",
    "syncConfig": {
      "notes": "تُضبط فترات القياس وفق القيم المعتمدة في الخادم عند توفرها (انظر Open Question 2)"
    }
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `400 VALIDATION_ERROR`: رمز الربط غير صالح أو منتهي الصلاحية، أو `explicitConsentAccepted` ليس `true`.
- `409 DEVICE_LIMIT_REACHED`: يوجد جهاز مرتبط مسبقاً لهذا الحساب.
- `422 UNSUPPORTED_OS`: `osName` ليس `Windows 11` (خارج نطاق MVP — القسم 2.2).

---

### 4.4 `POST /devices/current/credentials/revoke`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** إبطال بيانات اعتماد Agent الحالية (`device_credentials`) فوراً دون مسح سجل الجهاز، مما يوقف أي اتصال من Agent حتى إعادة الربط (`FR-02`).

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "deviceId": "uuid",
    "credentialsRevoked": true,
    "revokedAt": "2026-12-04T12:05:00.000Z"
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `404 NOT_FOUND`: لا يوجد جهاز مرتبط بالحساب.

---

### 4.5 `DELETE /devices/current`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** إلغاء ربط الحاسوب الحالي وإبطال بيانات اعتماده (`FR-02`, `7.4`). يمكن تمرير معامل اختياري لحذف البيانات التاريخية وفق سياسة الاحتفاظ المعتمدة.

**Query params:**
- `deleteDeviceData` (`boolean`, افتراضي `false`).

**Success response (`204`):** بدون جسم.

**Errors:**
- `404 NOT_FOUND`: لا يوجد جهاز مرتبط.

---

## 5. لوحة التحكم والمؤشرات (`Dashboard & Metrics`)

تخدم هذه المجموعة الشاشتين 3 و4 وتضمن عدم إظهار البيانات القديمة أو غير المتاحة كبيانات حية (`FR-03`, `FR-08`, `FR-11`, القسم 14).

### 5.1 `GET /dashboard`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** تجميع شامل لبيانات **لوحة التحكم الرئيسية (الشاشة 3)** مع احترام حالة عدم الربط وعدم الاتصال.

**Success response (`200` — عند وجود جهاز مرتبط):**
```json
{
  "success": true,
  "data": {
    "hasLinkedDevice": true,
    "deviceStatus": {
      "deviceId": "uuid",
      "deviceName": "DESKTOP-HOME",
      "connectionState": "online | offline | stale",
      "isStale": false,
      "lastSeenAt": "2026-12-04T12:00:00.000Z",
      "lastSyncAt": "2026-12-04T12:00:00.000Z",
      "overallHealth": "healthy | warning | critical | unknown"
    },
    "latestMetrics": { /* MetricSample DTO | null */ },
    "activeIssuesCount": 1,
    "unreadAlertsCount": 2,
    "recentAlerts": [ /* Notification DTO[], max 5 */ ],
    "recentDiagnostics": [ /* DiagnosticSessionSummary DTO[], max 5 */ ],
    "recentRepairs": [ /* RepairSummary DTO[], max 5 */ ],
    "pendingApprovalsCount": 1
  },
  "error": null,
  "meta": null
}
```
*(في حال عدم وجود جهاز مرتبط، يُعاد `hasLinkedDevice: false` مع الرسالة الإلزامية من `GET /devices/current`).*

---

### 5.2 `GET /metrics/latest`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** أحدث قياس مسجل للجهاز المرتبط مع توضيح طابع القياس الأصلي وحالة قِدم البيانات وتوافر الحساسات (`FR-03`, `FR-08`).

**Success response (`200`):** `MetricSample DTO` مع حقول `connectionState` و `isStale`.

**Errors:**
- `404 NOT_FOUND`: لا يوجد جهاز مرتبط.

---

### 5.3 `GET /metrics/history`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** السجل التاريخي لقياسات الأداء والمقارنة والاتجاهات لـ **صفحة تفاصيل مؤشرات الجهاز (الشاشة 4)** (`FR-03 ج`, `FR-07`).

**Query params:**
| الاسم | النوع | مطلوب | الافتراضي | الوصف |
|---|---|---|---|---|
| `from` | timestamp | لا | — | بداية الفترة الزمنية |
| `to` | timestamp | لا | — | نهاية الفترة الزمنية |
| `page` | int | لا | `1` | رقم الصفحة |
| `limit` | int | لا | `50` | الحد الأقصى `100` |

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "samples": [ /* MetricSample DTO[] */ ],
    "trendSummary": {
      "cpuAvgPercent": 34.5,
      "ramAvgPercent": 61.2,
      "storageFreeMinGb": 85.4,
      "transientSpikesFiltered": true
    }
  },
  "error": null,
  "meta": { "page": 1, "limit": 50, "total": 240 }
}
```

---

## 6. اتصال الـ Agent والمزامنة (`Agent Sync & Tasks`)

نقاط نهاية مخصصة حصراً للـ **Python Agent** عبر HTTPS/TLS باستخدام `Agent Bearer` (`FR-03`, `FR-10`, `5.2`, `8.1`).

### 6.1 `POST /agent/heartbeat`
**Auth:** Agent Bearer | **Actor:** agent  
**الوصف:** نبضة اتصال دورية من Agent لتحديث `last_seen_at` وحالة توافر الحساسات وإخبار Agent بوجود مهام فحص أو إصلاح منتظرة.

**Request body:**
```json
{
  "agentVersion": "1.0.0",
  "localQueueSize": 0,
  "sensorAvailability": {
    "battery": "available | unavailable",
    "temperature": "available | unavailable"
  },
  "timestamp": "2026-12-04T12:00:00.000Z"
}
```

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "serverTime": "2026-12-04T12:00:01.000Z",
    "hasPendingTasks": true,
    "pendingTaskCount": 1
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `401 TOKEN_INVALID`: اعتماد الجهاز مُبطل أو غير صالح.

---

### 6.2 `POST /agent/sync/batch`
**Auth:** Agent Bearer | **Actor:** agent  
**الوصف:** إرسال دفعة بيانات مراقبة (فورية أو مجمّعة في طابور الانتظار المحلي أثناء انقطاع الإنترنت) مع ضمان عدم التكرار (`Idempotency`) وحفظ التوقيت الأصلي للحدث (`occurredAt` — `FR-10`).

**Request body:**
```json
{
  "batchId": "uuid (idempotency key)",
  "metricSamples": [
    {
      "clientRecordId": "uuid",
      "occurredAt": "2026-12-04T11:45:00.000Z",
      "cpuPercent": 42.5,
      "ramPercent": 68.0,
      "ramUsedMb": 11141,
      "ramTotalMb": 16384,
      "storageUsedPercent": 71.2,
      "storageFreeGb": 142.5,
      "batteryPercent": null,
      "batteryStatus": "unavailable",
      "temperatureC": null,
      "temperatureStatus": "unavailable"
    }
  ],
  "systemEvents": [
    {
      "clientRecordId": "uuid",
      "occurredAt": "2026-12-04T11:46:12.000Z",
      "logSource": "System | Application",
      "eventCode": "<windows_event_id>",
      "severity": "info | warning | error | critical",
      "providerName": "string",
      "summary": "string (sanitized event message, no personal files/passwords)"
    }
  ],
  "softwareChanges": [
    {
      "clientRecordId": "uuid",
      "occurredAt": "2026-12-04T11:47:00.000Z",
      "action": "installed | removed | updated",
      "softwareName": "string",
      "version": "string | null",
      "publisher": "string | null"
    }
  ],
  "softwareUpdates": [
    {
      "clientRecordId": "uuid",
      "occurredAt": "2026-12-04T11:48:00.000Z",
      "updateType": "os | driver | system_component",
      "title": "string",
      "version": "string | null",
      "status": "installed | pending | failed"
    }
  ]
}
```

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "batchId": "uuid",
    "syncedAt": "2026-12-04T12:00:05.000Z",
    "acceptedCounts": {
      "metricSamples": 1,
      "systemEvents": 1,
      "softwareChanges": 1,
      "softwareUpdates": 1
    },
    "duplicateSkippedCount": 0
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `400 VALIDATION_ERROR`: حقل مفقود أو طابع زمني غير صالح.
- `401 TOKEN_INVALID`: اعتماد الجهاز غير صالح أو مُبطل.

---

### 6.3 `GET /agent/tasks/pending`
**Auth:** Agent Bearer | **Actor:** agent  
**الوصف:** سحب المهام المصادَق عليها والمنتظرة للـ Agent: إما مهام فحص تشخيصي محددة مسبقاً (`diagnostic_check`) أو مهام إصلاح موافَق عليها صراحةً من المستخدم (`approved_repair`). **لا تُصدر أبداً أوامر PowerShell حرة (`FR-04`, `FR-06`).**

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "diagnosticTasks": [
      {
        "taskId": "uuid",
        "sessionId": "uuid",
        "checkKey": "<predefined_check_key>",
        "parameters": {},
        "issuedAt": "2026-12-04T12:00:00.000Z"
      }
    ],
    "repairTasks": [
      {
        "executionId": "uuid (unique idempotency key)",
        "proposalId": "uuid",
        "approvalId": "uuid",
        "actionKey": "<predefined_repair_key>",
        "verificationCheckKey": "<predefined_check_key>",
        "approvedAt": "2026-12-04T12:01:00.000Z",
        "issuedAt": "2026-12-04T12:01:01.000Z"
      }
    ]
  },
  "error": null,
  "meta": null
}
```

---

### 6.4 `POST /agent/tasks/:taskId/diagnostic-result`
**Auth:** Agent Bearer | **Actor:** agent  
**الوصف:** إرسال نتيجة فحص تشخيصي نفذه Agent على الجهاز لتشغيل التحليل الهجين (قاعدة المعرفة + OpenAI API) في Backend (`القسم 11`).

**Request body:**
```json
{
  "sessionId": "uuid",
  "checkKey": "<predefined_check_key>",
  "status": "completed | failed | unavailable",
  "observedAt": "2026-12-04T12:00:20.000Z",
  "rawFindings": {},
  "errorMessage": "string | null"
}
```

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "taskId": "uuid",
    "sessionId": "uuid",
    "recorded": true
  },
  "error": null,
  "meta": null
}
```

---

## 7. التشخيص الهجين وقاعدة المعرفة (`Diagnostics & Knowledge Base`)

تخدم **صفحة التشخيصات والمشكلات (الشاشة 6)** وتُنفّذ تدفق القسم 11 و`FR-04` و`FR-11`.

### 7.1 `POST /diagnostics/sessions`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** بدء جلسة تشخيص وطلب فحص الجهاز (من الحاسوب أو عن بُعد من الهاتف). إذا كان Agent غير متصل، تُعاد حالة `waiting_for_agent` بوضوح (`202` — `FR-11`).

**Request body:**
```json
{
  "symptomDescription": "string (optional, max 1000)",
  "source": "manual_user_request | chat_escalation"
}
```

**Success response (`201` إذا كان Agent متصلاً وأُصدرت الفحوصات، أو `202` إذا كان غير متصل):**
```json
{
  "success": true,
  "data": {
    "session": { /* DiagnosticSession DTO */ },
    "deviceConnectionState": "online | offline | stale",
    "statusMessage": "تم جدولة الفحص وبانتظار عودة اتصال Agent"
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `404 NOT_FOUND`: لا يوجد جهاز مرتبط بالحساب.

---

### 7.2 `GET /diagnostics/sessions`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** استعراض جلسات التشخيص السابقة والحالية للجهاز المرتبط.

**Query params:**
| الاسم | النوع | مطلوب | الافتراضي | الوصف |
|---|---|---|---|---|
| `page` | int | لا | `1` | رقم الصفحة |
| `limit` | int | لا | `20` | الحد الأقصى `100` |
| `status` | string | لا | — | `waiting_for_agent \| running \| needs_more_checks \| completed \| undetermined \| failed` |

**Success response (`200`):** مصفوفة `DiagnosticSessionSummary DTO[]` مع `meta`.

---

### 7.3 `GET /diagnostics/sessions/:id`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب تفاصيل جلسة التشخيص الكاملة مع النتائج مفصولة بصرياً إلى: مشكلة مؤكدة / احتمال / توصية (`8.3`)، وما تم فحصه وما لم يُفحص، ودرجة الثقة، والمقترحات المرتبطة (`FR-04`, القسم 11).

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "session": { /* DiagnosticSession DTO */ },
    "findings": [ /* DiagnosticFinding DTO[] */ ],
    "repairProposals": [ /* RepairProposalSummary DTO[] */ ]
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `404 NOT_FOUND`: الجلسة غير موجودة أو لا تخص جهاز المستخدم.

---

### 7.4 `GET /knowledge-articles/:id`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** عرض مقال قاعدة المعرفة (`knowledge_articles`) المرتبط بنتيجة التشخيص لشرح المشكلة وخطوات التحقق والحلول الموثوقة.

**Success response (`200`):** `KnowledgeArticle DTO`.

**Errors:**
- `404 NOT_FOUND`: المقال غير موجود.

---

## 8. المحادثة مع الفني الذكي (`Technician Chat`)

تخدم **صفحة المحادثة مع الفني (الشاشة 5)** وتضمن مشاركة سجل المحادثات نفسه بين الحاسوب والهاتف (`FR-05`, `FR-11`, `3.2`).

### 8.1 `GET /chat/sessions`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب قائمة محادثات المستخدم الموحدة عبر الحاسوب والهاتف (`FR-11`).

**Query params:** `page`, `limit`.  
**Success response (`200`):** مصفوفة `ChatSession DTO[]` مع `meta`.

---

### 8.2 `POST /chat/sessions`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** إنشاء جلسة محادثة جديدة مع الفني الذكي.

**Request body:**
```json
{
  "title": "string (optional, max 120)",
  "diagnosticSessionId": "uuid (optional)"
}
```

**Success response (`201`):** `ChatSession DTO`.

---

### 8.3 `GET /chat/sessions/:id/messages`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب سجل رسائل جلسة المحادثة المشترك بين الحاسوب والهاتف.

**Query params:** `page`, `limit`.  
**Success response (`200`):** مصفوفة `ChatMessage DTO[]` مع `meta`.

---

### 8.4 `POST /chat/sessions/:id/messages`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** إرسال رسالة جديدة للمحادثة باللغة الطبيعية؛ يقرأ Backend بيانات الجهاز المصرح بها فقط، ويستعين بمحرك القواعد وقاعدة المعرفة وOpenAI API لصياغة رد احترافي ومباشر يوضح ما تم فحصه وما لم يُفحص ودرجة الثقة (`FR-05`, `3.2`). لا يولّد أي أوامر تنفيذية للـ Agent.

**Request body:**
```json
{
  "content": "string (required, min 1, max 2000)"
}
```

**Success response (`201`):**
```json
{
  "success": true,
  "data": {
    "userMessage": { /* ChatMessage DTO */ },
    "assistantMessage": {
      "id": "uuid",
      "sessionId": "uuid",
      "role": "assistant",
      "content": "string",
      "confidenceLevel": "confirmed | high | medium | low | undetermined",
      "checkedItems": [ "string" ],
      "uncheckedItems": [ "string" ],
      "suggestedDiagnosticSessionId": "uuid | null",
      "suggestedProposalId": "uuid | null",
      "createdAt": "2026-12-04T12:02:00.000Z"
    }
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `404 NOT_FOUND`: الجلسة غير موجودة أو لا تخص المستخدم.
- `409 DEVICE_NOT_LINKED`: لم يربط المستخدم حاسوباً بعد (يُرجع التوجيه لربط الحاسوب).
- `503 AI_UNAVAILABLE`: تعذر الوصول إلى OpenAI API مؤقتاً (`FR-10` — تتوقف خدمة الذكاء السحابي مع إبقاء بيانات المراقبة متاحة).

---

## 9. الإصلاح الموجّه والموافقة (`Assisted Repairs`)

تخدم **صفحة تفاصيل الإصلاح والموافقة عليه (الشاشة 7)** وتنفيذ Agent عبر القائمة المحددة مسبقاً فقط (`FR-06`, `7.2`, `7.3`, `8.1`).

### 9.1 `GET /repairs/proposals`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** قائمة مقترحات الإصلاح للجهاز المرتبط مع إمكانية التصفية حسب الحالة.

**Query params:** `page`, `limit`, `status` (`pending_approval | approved | rejected | queued_for_agent | executing | completed | failed`).  
**Success response (`200`):** مصفوفة `RepairProposalSummary DTO[]` مع `meta`.

---

### 9.2 `GET /repairs/proposals/:id`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** عرض تفاصيل الإصلاح المقترح قبل الموافقة عليه: المشكلة المستهدفة، ما الذي سيتغير، سبب الاقتراح، المخاطر والآثار المحتملة، وحالة الموافقة/التنفيذ/التحقق (`FR-06`, `7.3`, `8.3`).

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "proposal": { /* RepairProposal DTO */ },
    "approval": { /* RepairApproval DTO | null */ },
    "execution": { /* RepairExecution DTO | null */ }
  },
  "error": null,
  "meta": null
}
```

---

### 9.3 `POST /repairs/proposals/:id/decision`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** تسجيل القرار الصريح للمستخدم (**موافقة صريحة** أو **رفض**) على إصلاح محدد، مع حفظ سجل التدقيق (`repair_approvals`)، وإصدار مهمة تنفيذ بمعرف فريد (`executionId`) عند الموافقة (`FR-06`, `7.3`, `8.1`).

**Request body:**
```json
{
  "decision": "approved | rejected",
  "acknowledgedRisks": true,
  "note": "string (optional, max 500)"
}
```
*(يجب أن يكون `acknowledgedRisks: true` عندما يكون `decision === "approved"`).*

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "proposalId": "uuid",
    "approval": { /* RepairApproval DTO */ },
    "execution": {
      "id": "uuid",
      "status": "waiting_for_agent | queued",
      "deviceConnectionState": "online | offline | stale"
    }
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `400 VALIDATION_ERROR`: لم يُؤكَّد الاطلاع على المخاطر عند الموافقة.
- `409 INVALID_STATE`: تم اتخاذ قرار مسبق على هذا المقترح (يمنع إعادة التنفيذ المكرر — `8.1`, `14`).
- `422 INVALID_REPAIR_ACTION`: الإجراء غير مدرج في القائمة المعتمدة والمختبرة مسبقاً.

---

### 9.4 `POST /agent/repairs/:executionId/result`
**Auth:** Agent Bearer | **Actor:** agent  
**الوصف:** إرسال نتيجة تنفيذ الإصلاح وإعادة الفحص للتحقق (Verification) من Agent إلى Backend (`FR-06`, `7.3`, `8.1`, القسم 11).

**Request body:**
```json
{
  "proposalId": "uuid",
  "approvalId": "uuid",
  "actionKey": "<predefined_repair_key>",
  "executionStatus": "succeeded | failed | rejected_by_agent",
  "executedAt": "2026-12-04T12:03:00.000Z",
  "verification": {
    "performed": true,
    "status": "improved | unchanged | worsened | failed",
    "beforeMetricsOrState": {},
    "afterMetricsOrState": {},
    "verifiedAt": "2026-12-04T12:03:20.000Z"
  },
  "errorMessage": "string | null"
}
```

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "executionId": "uuid",
    "recorded": true,
    "finalStatus": "completed | failed"
  },
  "error": null,
  "meta": null
}
```

**Errors:**
- `409 DUPLICATE_EXECUTION`: نتيجة هذا الـ `executionId` مسجلة مسبقاً (`Idempotency`).
- `403 APPROVAL_REQUIRED`: عدم تطابق `approvalId` مع موافقة صريحة صالحة.

---

## 10. ذاكرة الحاسوب والسجلات (`Device History`)

تخدم **الشاشة 8 (سجل الأعطال والإصلاحات)** و**الشاشة 9 (سجل البرامج والتحديثات)** (`FR-07`).

### 10.1 `GET /history/faults-repairs`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** استعراض السجل الزمني للأعطال المكتشفة والمبلَّغ عنها، ونتائج الفحوصات، والإصلاحات المقترحة والمنفذة والمرفوضة والفاشلة مع تفاصيل التدقيق (`7.3`).

**Query params:**
| الاسم | النوع | مطلوب | الافتراضي | الوصف |
|---|---|---|---|---|
| `page` | int | لا | `1` | رقم الصفحة |
| `limit` | int | لا | `20` | الحد الأقصى `100` |
| `entryType` | string | لا | `all` | `all \| fault \| diagnostic \| repair` |
| `from` | timestamp | لا | — | بداية الفترة |
| `to` | timestamp | لا | — | نهاية الفترة |

**Success response (`200`):** مصفوفة `FaultRepairHistoryItem DTO[]` مع `meta`.

---

### 10.2 `GET /history/software-updates`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** استعراض سجل البرامج المثبتة أو المحذوفة (وفق نطاق الجمع المعتمد) وسجل تحديثات النظام والتعريفات (`FR-07`).

**Query params:**
| الاسم | النوع | مطلوب | الافتراضي | الوصف |
|---|---|---|---|---|
| `page` | int | لا | `1` | رقم الصفحة |
| `limit` | int | لا | `20` | الحد الأقصى `100` |
| `category` | string | لا | `all` | `all \| installed_software \| software_updates` |
| `search` | string | لا | — | بحث باسم البرنامج أو التحديث |
| `from` | timestamp | لا | — | بداية الفترة |
| `to` | timestamp | لا | — | نهاية الفترة |

**Success response (`200`):** مصفوفة `SoftwareUpdateHistoryItem DTO[]` مع `meta`.

---

## 11. التقارير والإشعارات (`Reports & Notifications`)

تخدم **صفحة التقارير والإشعارات (الشاشة 10)** (`FR-09`).

### 11.1 `GET /reports`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** قائمة التقارير الدورية (اليومية والأسبوعية) للجهاز المرتبط.

**Query params:** `page`, `limit`, `periodType` (`daily | weekly`).  
**Success response (`200`):** مصفوفة `PeriodicReportSummary DTO[]` مع `meta`.

---

### 11.2 `GET /reports/:id`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** جلب محتوى التقرير الدوري الكامل (ملخص الحالة، التغيرات، الأعطال، الإصلاحات).

**Success response (`200`):** `PeriodicReport DTO`.

---

### 11.3 `GET /notifications`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** قائمة الإشعارات والتنبيهات الفورية للأعطال الخطيرة مع توضيح سبب التنبيه ومصدره (`FR-09`).

**Query params:** `page`, `limit`, `unreadOnly` (`boolean`), `severity` (`critical | warning | info`).  
**Success response (`200`):** مصفوفة `Notification DTO[]` مع `meta` (شاملاً `unreadCount`).

---

### 11.4 `PATCH /notifications/:id/read`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** تحديد تنبيه واحد كمقروء.

**Success response (`200`):** `{ "id": "uuid", "isRead": true, "readAt": "..." }`.

---

### 11.5 `PATCH /notifications/read-all`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** تحديد جميع التنبيهات غير المقروءة كمقروءة.

**Success response (`200`):** `{ "updatedCount": 3 }`.

---

## 12. الخصوصية ونطاق الجمع (`Privacy`)

تخدم **إعدادات الحساب والجهاز والخصوصية (الشاشة 11)** تطبيقاً لقسم `7.4` (تقليل البيانات).

### 12.1 `GET /privacy/collection-scope`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** إرجاع بيان واضح للبيانات التي يجمعها Agent والغرض من جمعها، وما لا يتم جمعه نهائياً (كالملفات الشخصية وكلمات المرور)، وسياسة الاحتفاظ المعتمدة.

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "collectedCategories": [
      { "category": "performance_metrics", "purpose": "مراقبة حالة CPU وRAM والتخزين والبطارية والحرارة واكتشاف التدهور" },
      { "category": "system_events", "purpose": "رصد أعطال Windows وسجلات الأخطاء ذات الصلة" },
      { "category": "software_and_updates", "purpose": "توثيق تغيرات البرامج وتحديثات النظام والتعريفات المؤثرة على الاستقرار" }
    ],
    "excludedData": [
      "محتويات الملفات الشخصية للمستخدم",
      "كلمات المرور",
      "الملفات المرفوعة دون وظيفة مستقلة وموافقة صريحة"
    ],
    "retentionPolicy": "تخضع لحسم سياسة الاحتفاظ المعتمدة (انظر Open Question 6)"
  },
  "error": null,
  "meta": null
}
```

---

### 12.2 `DELETE /privacy/device-data`
**Auth:** User Bearer | **Actor:** user  
**الوصف:** حذف بيانات الجهاز المخزنة (القياسات، الأحداث، سجلات البرامج والتحديثات، جلسات التشخيص والتقارير) وفق سياسة الاحتفاظ المعتمدة، مع اشتراط تأكيد صريح (`7.4`).

**Request body:**
```json
{
  "confirmDeletion": true
}
```

**Success response (`200`):**
```json
{
  "success": true,
  "data": {
    "deleted": true,
    "deletedAt": "2026-12-04T12:05:00.000Z"
  },
  "error": null,
  "meta": null
}
```

---

## 13. الملحق أ — نماذج البيانات المشتركة (Shared DTOs)

### 13.1 `Profile`
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "fullName": "string | null",
  "createdAt": "2026-12-04T10:00:00.000Z"
}
```

### 13.2 `Device` (`DeviceSummary` و `Device`)
```json
{
  "id": "uuid",
  "userId": "uuid",
  "deviceName": "DESKTOP-HOME",
  "osName": "Windows 11",
  "osVersion": "24H2",
  "architecture": "x64",
  "agentVersion": "1.0.0",
  "connectionState": "online | offline | stale",
  "lastSeenAt": "2026-12-04T12:00:00.000Z",
  "lastSyncAt": "2026-12-04T12:00:00.000Z",
  "linkedAt": "2026-12-04T10:05:00.000Z"
}
```

### 13.3 `MetricSample`
```json
{
  "id": "uuid",
  "deviceId": "uuid",
  "occurredAt": "2026-12-04T12:00:00.000Z",
  "syncedAt": "2026-12-04T12:00:01.000Z",
  "cpuPercent": 38.4,
  "ramPercent": 64.0,
  "ramUsedMb": 10485,
  "ramTotalMb": 16384,
  "storageUsedPercent": 70.1,
  "storageFreeGb": 148.0,
  "batteryPercent": null,
  "batteryStatus": "available | unavailable",
  "temperatureC": null,
  "temperatureStatus": "available | unavailable"
}
```

### 13.4 `DiagnosticSession` و `DiagnosticFinding`
```json
{
  "id": "uuid",
  "deviceId": "uuid",
  "status": "waiting_for_agent | running | needs_more_checks | completed | undetermined | failed",
  "triggerSource": "auto_monitoring | manual_user_request | chat_escalation",
  "summary": "string | null",
  "createdAt": "2026-12-04T12:00:00.000Z",
  "completedAt": "2026-12-04T12:01:00.000Z"
}
```

```json
{
  "id": "uuid",
  "sessionId": "uuid",
  "classification": "confirmed_issue | probable_cause | recommendation | undetermined",
  "confidenceLevel": "high | medium | low | undetermined",
  "title": "string",
  "explanation": "string",
  "evidence": [ "string" ],
  "checkedItems": [ "string" ],
  "uncheckedItems": [ "string" ],
  "knowledgeArticleId": "uuid | null"
}
```

### 13.5 `RepairProposal`, `RepairApproval`, `RepairExecution`
```json
{
  "id": "uuid",
  "deviceId": "uuid",
  "sessionId": "uuid",
  "findingId": "uuid | null",
  "actionKey": "<predefined_repair_key>",
  "title": "string",
  "whatWillChange": "string",
  "whyProposed": "string",
  "risksAndSideEffects": "string",
  "status": "pending_approval | approved | rejected | queued_for_agent | executing | completed | failed",
  "createdAt": "2026-12-04T12:01:00.000Z"
}
```

```json
{
  "id": "uuid",
  "proposalId": "uuid",
  "userId": "uuid",
  "decision": "approved | rejected",
  "risksDisplayedSnapshot": "string",
  "decidedAt": "2026-12-04T12:02:00.000Z"
}
```

```json
{
  "id": "uuid",
  "proposalId": "uuid",
  "approvalId": "uuid",
  "status": "waiting_for_agent | queued | executing | completed | failed",
  "executedAt": "2026-12-04T12:03:00.000Z",
  "verificationStatus": "improved | unchanged | worsened | failed | pending",
  "beforeState": {},
  "afterState": {},
  "errorMessage": "string | null"
}
```

### 13.6 `Notification` و `PeriodicReport`
```json
{
  "id": "uuid",
  "deviceId": "uuid",
  "severity": "critical | warning | info",
  "title": "string",
  "body": "string",
  "reason": "string (سبب التنبيه كما في FR-09)",
  "source": "string (مصدر التنبيه كما في FR-09)",
  "isRead": false,
  "readAt": null,
  "createdAt": "2026-12-04T12:00:00.000Z"
}
```

```json
{
  "id": "uuid",
  "deviceId": "uuid",
  "periodType": "daily | weekly",
  "periodStart": "2026-12-03T00:00:00.000Z",
  "periodEnd": "2026-12-04T00:00:00.000Z",
  "healthSummary": "string",
  "changesSummary": {},
  "faultsCount": 1,
  "repairsCount": 1,
  "createdAt": "2026-12-04T00:05:00.000Z"
}
```

### 13.7 `ChatSession` و `ChatMessage`
```json
{
  "id": "uuid",
  "deviceId": "uuid | null",
  "title": "string",
  "diagnosticSessionId": "uuid | null",
  "createdAt": "2026-12-04T12:00:00.000Z",
  "updatedAt": "2026-12-04T12:02:00.000Z"
}
```

```json
{
  "id": "uuid",
  "sessionId": "uuid",
  "role": "user | assistant",
  "content": "string",
  "confidenceLevel": "confirmed | high | medium | low | undetermined | null",
  "diagnosis": {
    "presentation": "diagnosis | metrics | processes",
    "problem": "string",
    "confidenceLevel": "confirmed | high | medium | low | undetermined",
    "evidence": ["string"],
    "possibleCauses": ["string"],
    "suggestedSolutions": ["string"],
    "metrics": { "observedAt": "ISO 8601 | null", "cpuPercent": "number | null", "ramPercent": "number | null", "storageUsedPercent": "number | null", "batteryPercent": "number | null", "temperatureC": "number | null" },
    "deviceStatus": { "connectionState": "online | offline | stale | unknown", "lastSeenAt": "ISO 8601 | null", "lastSyncAt": "ISO 8601 | null", "latestMeasurementAgeSeconds": "integer | null" }
  },
  "checkedItems": [ "string" ],
  "uncheckedItems": [ "string" ],
  "createdAt": "2026-12-04T12:02:00.000Z"
}
```

---

## 14. الملحق ب — رموز الأخطاء القياسية (Error Codes)

| الرمز (`error.code`) | رمز HTTP | الوصف |
|---|---|---|
| `AUTH_REQUIRED` | `401` | رمز المصادقة مفقود أو بيانات الدخول غير صحيحة |
| `TOKEN_EXPIRED` | `401` | انتهت صلاحية `accessToken` — استخدم `/auth/refresh` |
| `TOKEN_INVALID` | `401` | الرمز أو اعتماد الجهاز غير صالح أو تم إبطاله |
| `FORBIDDEN` | `403` | لا يملك الحساب أو Agent صلاحية تنفيذ هذا الطلب |
| `APPROVAL_REQUIRED` | `403` | لا يمكن تنفيذ أي إصلاح بدون موافقة صريحة مسجلة |
| `NOT_FOUND` | `404` | المورد أو الجهاز غير موجود أو لا يخص المستخدم |
| `VALIDATION_ERROR` | `400` | فشل التحقق من صحة المدخلات (`error.fields`) |
| `DUPLICATE` | `409` | تكرار البريد الإلكتروني أو قيمة فريدة |
| `DUPLICATE_EXECUTION` | `409` | محاولة تكرار تنفيذ إصلاح مسجل مسبقاً |
| `DEVICE_LIMIT_REACHED` | `409` | الحساب مرتبط مسبقاً بحاسوب واحد (حد MVP) |
| `DEVICE_NOT_LINKED` | `409` | لا يوجد حاسوب مرتبط بالحساب بعد |
| `INVALID_STATE` | `409` | العملية غير مسموحة في الحالة الحالية للمورد |
| `UNSUPPORTED_OS` | `422` | نظام التشغيل غير مدعوم في MVP (Windows 11 فقط) |
| `INVALID_REPAIR_ACTION` | `422` | الإجراء خارج قائمة الإصلاحات المعتمدة والمختبرة مسبقاً |
| `AI_UNAVAILABLE` | `503` | خدمة OpenAI API غير متاحة حالياً أو الاتصال السحابي منقطع |
| `INTERNAL` | `500` | خطأ داخلي غير متوقع في الخادم |

---

## 15. الملحق ج — الافتراضات والأسئلة المفتوحة الخاصة بالـ API

تتسق هذه البنود مع القسم 14 من `new files/architecture.md` دون اختراع قرارات تخص المحتوى الفعلي غير المتوفر في `ressources/`:

### 15.1 الأسئلة المفتوحة (Open Questions)
1. **قائمة قيم `actionKey` و `checkKey` و `eventCode`:** تبقى كمعرّفات مجردة في العقد لحين توفير المحتوى الفعلي (`ressources/` أو تحديد القائمة الأولى للإصلاحات والفحوصات المعتمدة المشار إليها في القسم 16 من `Cahier_charge.md`).
2. **القيم الرقمية في `syncConfig` وعتبة `stale`:** لم يحدد `Cahier_charge.md` بعدُ فترات القياس الرقمية ولا المهلة الزمنية لاعتبار الجهاز `offline` أو `stale`.
3. **آلية الإشعار الفوري للواجهة (Polling vs Web Push / SSE):** يغطي العقد الاستعلام عبر REST (`GET /notifications`, `GET /dashboard`, `GET /agent/tasks/pending`)، بينما يُحسم خيار الإشعارات الفورية الدفعية (مثل PWA Web Push أو SSE) في `backend-plan.md` و`frontend-plan.md`.
4. **بنية `chat_sessions` و `chat_messages`:** اعتُمدت في الملحق أ استناداً إلى الافتراض المعماري `A-03` لتغطية اشتراك سجل المحادثات (`FR-05`, `FR-11`) على أن تُثبت في مخطط PostgreSQL التفصيلي خلال Phase 3.

### 15.2 الافتراضات الموثقة (Assumptions)
- **A-API-01 (تسليم مهام Agent عبر HTTPS Polling):** اتساقاً مع `A-01` في `architecture.md`، يستعلم Agent عن المهام عبر `GET /agent/tasks/pending` بعد كل نبضة أو دورياً عبر HTTPS/TLS.
- **A-API-02 (مشاركة المعرفات الموحدة عبر UUID):** تستخدم جميع النقاط النهائية معرفات `UUID` متوافقة مع PostgreSQL/Supabase.
- **A-API-03 (ترتيب العرض والاستقرار الزمني):** جميع نقاط التاريخ والقياسات تعتمد الطابع الزمني الأصلي للحدوث (`occurredAt`) في الترتيب والفرز تنفيذاً لـ `FR-10`.
