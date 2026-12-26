# Контракт REST API (`Mini Issue Tracker`)

> **Єдине джерело істини:** правила валідації полів, нормалізації пробілів, матриця переходів станів 3×3, правила часткового оновлення (`PATCH`), порядок перевірок і правила впорядкування визначено в [`docs/requirements.md`](./requirements.md) (§5–§9). Цей контракт задає HTTP-методи, маршрути, структури запитів/відповідей, коди статусів і приклади відповідно до `docs/requirements.md` без суперечливого дублювання.

---

## 1. Загальні угоди

- **Базовий URL (локально):** `http://127.0.0.1:8000`
- **Формат тіла запитів і відповідей:** `application/json; charset=utf-8`
- **Формат часу:** ISO 8601 UTC із суфіксом `Z` (наприклад, `2026-12-25T10:15:30Z`)
- **Суворість схем:** у всіх JSON-тілах запитів діє `extra="forbid"` (невідомі або системні поля `id`, `created_at`, `status` у `POST /issues` чи `PATCH /issues/{id}` → `422`)
- **Єдина семантика HTTP-кодів:**
  - `200 OK` — успішне читання, часткове оновлення або зміна/ідемпотентне підтвердження статусу;
  - `201 Created` — успішне створення заявки або коментаря;
  - `404 Not Found` — заявку з переданим `id` не знайдено (`{"detail": "Issue not found"}`);
  - `409 Conflict` — конфлікт стану заявки (заборонений перехід статусу або спроба `PATCH /issues/{id}` для заявки в статусі `CLOSED`; `{"detail": "..."}`);
  - `422 Unprocessable Entity` — некоректні вхідні дані (помилка схеми, меж, регістру, `null` для non-nullable поля, порожній `PATCH {}`, невідоме поле, невалідний query-фільтр або неіснуючий `assignee_id`/`author_id` поза `{1, 2}`).

---

## 2. Зведена таблиця маршрутів

| № | Метод і шлях | Призначення | Успіх | Помилки | Посилання на вимоги |
| --- | --- | --- | --- | --- | --- |
| 1 | `GET /health` | Технічна перевірка працездатності сервісу | `200` | — | `NFR-01` |
| 2 | `GET /users` | Повернути два фіксовані тестові користувачі | `200` | — | `docs/requirements.md` §1.3, §5.1 |
| 3 | `POST /issues` | Створити нову заявку | `201` | `422` | `FR-01`, `FR-05`, `FR-07`, `US-01` |
| 4 | `GET /issues` | Повернути список заявок з опціональними фільтрами `status` і `priority` (`AND`) | `200` | `422` | `FR-02`, `US-02` |
| 5 | `GET /issues/{id}` | Повернути одну заявку за ідентифікатором | `200` | `404`, `422` | `FR-02`, `US-02` |
| 6 | `PATCH /issues/{id}` | Частково змінити `title`, `description`, `priority` та/або `assignee_id` | `200` | `404`, `409`, `422` | `FR-03`, `FR-05`, `FR-07`, `US-03`, `US-05` |
| 7 | `PATCH /issues/{id}/status` | Окрема операція зміни статусу за матрицею 3×3 | `200` | `404`, `409`, `422` | `FR-04`, `FR-07`, `US-04` |
| 8 | `POST /issues/{id}/comments` | Додати коментар до наявної заявки (включно з `CLOSED`) | `201` | `404`, `422` | `FR-06`, `FR-07`, `US-06` |
| 9 | `GET /issues/{id}/comments` | Повернути коментарі наявної заявки у порядку створення | `200` | `404`, `422` | `FR-06`, `US-06` |
| 10 | `POST /issues/{id}/triage` | Отримати read-only AI-рекомендацію (`category`, `priority`, `summary`) без зміни заявки | `200` | `404`, `422` | `FR-08`, `US-08` (`AC-08-01`–`AC-08-04`, ЛР4) |

---

## 3. Детальний опис маршрутів

### 3.1. `GET /health`
- **Параметри:** немає.
- **Успішна відповідь `200 OK`:**
```json
{
  "status": "ok"
}
```

---

### 3.2. `GET /users`
- **Параметри:** немає.
- **Успішна відповідь `200 OK`:** список двох тестових користувачів, впорядкований за `id ASC`.
```json
[
  { "id": 1, "name": "Agent A" },
  { "id": 2, "name": "Agent B" }
]
```

---

### 3.3. `POST /issues`
- **Тіло запиту (JSON):**
  - `title` (`string`, обов'язкове) — правила див. `docs/requirements.md` §5.2 (`3..120` після `strip()`).
  - `description` (`string`, необов'язкове, типово `""`, `null` заборонено) — `0..2000` символів.
  - `priority` (`string`, необов'язкове, типово `"medium"`) — `"low" | "medium" | "high"`.
  - `assignee_id` (`integer | null`, необов'язкове, типово `null`) — `1`, `2` або `null` (суворе `int`).
  - Передавання `id`, `status`, `created_at` або невідомих полів заборонено (`422`).
- **Коди відповідей:** `201 Created`, `422 Unprocessable Entity`.
- **Приклад запиту:**
```json
{
  "title": "  Login button does not respond  ",
  "description": "Clicking Sign In on Firefox produces no request.",
  "priority": "high"
}
```
- **Приклад успішної відповіді (`201 Created`):**
```json
{
  "id": 1,
  "title": "Login button does not respond",
  "description": "Clicking Sign In on Firefox produces no request.",
  "status": "OPEN",
  "priority": "high",
  "assignee_id": null,
  "created_at": "2026-12-25T10:15:30Z"
}
```
- **Приклад помилки (`422 Unprocessable Entity` — занадто коротка назва після обрізання пробілів):**
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["body", "title"],
      "msg": "Value error, title must be between 3 and 120 characters after trimming",
      "input": "  ab  "
    }
  ]
}
```

---

### 3.4. `GET /issues`
- **Query-параметри:**
  - `status` (`string`, необов'язковий) — `"OPEN" | "IN_PROGRESS" | "CLOSED"` (чутливий до регістру).
  - `priority` (`string`, необов'язковий) — `"low" | "medium" | "high"` (чутливий до регістру).
  - Обидва параметри разом об'єднуються логічним **`AND`**.
  - Невалідне значення, неправильний регістр або порожній рядок (`?status=`, `?priority=`) → `422`.
- **Впорядкування:** `created_at ASC, id ASC` (`docs/requirements.md` §9.2).
- **Коди відповідей:** `200 OK` (порожній масив `[]`, якщо збігів немає), `422 Unprocessable Entity`.
- **Приклад запиту:** `GET /issues?status=OPEN&priority=high`
- **Приклад успішної відповіді (`200 OK`):**
```json
[
  {
    "id": 1,
    "title": "Login button does not respond",
    "description": "Clicking Sign In on Firefox produces no request.",
    "status": "OPEN",
    "priority": "high",
    "assignee_id": null,
    "created_at": "2026-12-25T10:15:30Z"
  }
]
```

---

### 3.5. `GET /issues/{id}`
- **Path-параметр:** `id` (`integer >= 1`).
- **Коди відповідей:** `200 OK` (об'єкт заявки без вкладеного масиву коментарів), `404 Not Found`, `422 Unprocessable Entity` (нецілочисельний або `<= 0` path `id`).
- **Приклад запиту:** `GET /issues/1`
- **Приклад успішної відповіді (`200 OK`):**
```json
{
  "id": 1,
  "title": "Login button does not respond",
  "description": "Clicking Sign In on Firefox produces no request.",
  "status": "OPEN",
  "priority": "high",
  "assignee_id": 1,
  "created_at": "2026-12-25T10:15:30Z"
}
```

---

### 3.6. `PATCH /issues/{id}`
- **Path-параметр:** `id` (`integer >= 1`).
- **Тіло запиту (JSON):** будь-яка непорожня підмножина дозволених полів `{title, description, priority, assignee_id}`.
- **Поведінка:** повністю визначається правилами часткового оновлення, атомарності та 5-крокового порядку перевірок у [`docs/requirements.md` §6.2 та §7](./requirements.md):
  - відсутнє поле не змінюється;
  - `assignee_id: null` знімає призначення;
  - `null` для `title`/`description`/`priority`, порожнє тіло `{}` або зайве поле (`status`, `id`, `created_at`) → `422`;
  - змішаний запит (валідне + невалідне поле) відхиляється атомарно без збереження жодної зміни;
  - валідний за схемою `PATCH` для закритої заявки (`CLOSED`) → `409 Conflict`.
- **Коди відповідей:** `200 OK`, `404 Not Found`, `409 Conflict`, `422 Unprocessable Entity`.
- **Приклад запиту (призначення виконавця та зміна пріоритету):**
```json
{
  "priority": "medium",
  "assignee_id": 2
}
```
- **Приклад успішної відповіді (`200 OK`):**
```json
{
  "id": 1,
  "title": "Login button does not respond",
  "description": "Clicking Sign In on Firefox produces no request.",
  "status": "OPEN",
  "priority": "medium",
  "assignee_id": 2,
  "created_at": "2026-12-25T10:15:30Z"
}
```
- **Приклад помилки (`409 Conflict` — спроба редагування закритої заявки):**
```json
{
  "detail": "Closed issue cannot be edited"
}
```

---

### 3.7. `PATCH /issues/{id}/status`
- **Path-параметр:** `id` (`integer >= 1`).
- **Тіло запиту (JSON):** рівно одне обов'язкове поле `status` (`"OPEN" | "IN_PROGRESS" | "CLOSED"`, чутливе до регістру; зайві поля заборонено).
- **Поведінка:** повністю визначається матрицею 3×3 у [`docs/requirements.md` §6.1](./requirements.md):
  - дозволені переходи (`OPEN→IN_PROGRESS`, `IN_PROGRESS→CLOSED`, `OPEN→CLOSED`) оновлюють статус і повертають `200 OK`;
  - повторне встановлення поточного статусу (`OPEN→OPEN`, `IN_PROGRESS→IN_PROGRESS`, `CLOSED→CLOSED`) є ідемпотентним no-op і повертає `200 OK` без зміни даних;
  - заборонені зворотні переходи (`IN_PROGRESS→OPEN`, `CLOSED→OPEN`, `CLOSED→IN_PROGRESS`) повертають `409 Conflict` без зміни даних.
- **Коди відповідей:** `200 OK`, `404 Not Found`, `409 Conflict`, `422 Unprocessable Entity`.
- **Приклад запиту:**
```json
{
  "status": "CLOSED"
}
```
- **Приклад успішної відповіді (`200 OK`):**
```json
{
  "id": 1,
  "title": "Login button does not respond",
  "description": "Clicking Sign In on Firefox produces no request.",
  "status": "CLOSED",
  "priority": "medium",
  "assignee_id": 2,
  "created_at": "2026-12-25T10:15:30Z"
}
```
- **Приклад помилки (`409 Conflict` — спроба переходу `CLOSED → OPEN`):**
```json
{
  "detail": "Transition from CLOSED to OPEN is not allowed"
}
```

---

### 3.8. `POST /issues/{id}/comments`
- **Path-параметр:** `id` (`integer >= 1`).
- **Тіло запиту (JSON):**
  - `author_id` (`integer`, обов'язкове) — суворе `int >= 1`, має належати до `users` (`1` або `2`, інакше `422` на кроці 4).
  - `body` (`string`, обов'язкове) — правила див. `docs/requirements.md` §5.3 (`len(body) <= 1000` до `strip()`, `len(body.strip()) >= 1` після `strip()`, зберігається `body.strip()`).
- **Допустимість для `CLOSED`:** дозволено (`docs/requirements.md` §6.2).
- **Коди відповідей:** `201 Created`, `404 Not Found` (заявки `{id}` не існує), `422 Unprocessable Entity`.
- **Приклад запиту:**
```json
{
  "author_id": 1,
  "body": "  Verified fix on staging after closing.  "
}
```
- **Приклад успішної відповіді (`201 Created`):**
```json
{
  "id": 1,
  "issue_id": 1,
  "author_id": 1,
  "body": "Verified fix on staging after closing.",
  "created_at": "2026-12-25T10:20:00Z"
}
```
- **Приклад помилки (`422 Unprocessable Entity` — невідомий автор коментаря для існуючої заявки):**
```json
{
  "detail": "Unknown user id: 99"
}
```

---

### 3.9. `GET /issues/{id}/comments`
- **Path-параметр:** `id` (`integer >= 1`).
- **Впорядкування:** `created_at ASC, id ASC` (`docs/requirements.md` §9.2).
- **Коди відповідей:** `200 OK` (масив коментарів або `[]`, якщо коментарів ще немає), `404 Not Found` (заявки `{id}` не існує), `422 Unprocessable Entity`.
- **Приклад запиту:** `GET /issues/1/comments`
- **Приклад успішної відповіді (`200 OK`):**
```json
[
  {
    "id": 1,
    "issue_id": 1,
    "author_id": 1,
    "body": "Verified fix on staging after closing.",
    "created_at": "2026-12-25T10:20:00Z"
  }
]
```

---

### 3.10. `POST /issues/{id}/triage` (ЛР4, `FR-08`)
- **Path-параметр:** `id` (`integer >= 1`).
- **Тіло запиту:** не потрібне (назва й опис читаються з наявної заявки в SQLite).
- **Поведінка (read-only):** ніколи не змінює заявку чи її коментарі. Спочатку шукає заявку за `id` (якщо не існує → `404 Not Found` до звернення до провайдера, `0` викликів). Для існуючої заявки формує пораду залежно від налаштувань `provider` (`disabled` | `mock` | `llm`) і режиму алгоритму (`baseline` | `agent`); при будь-якому збої провайдера або невалідному виводі (> 4096 байтів UTF-8, битий JSON, порушення схеми `Suggestion` / дій агента) повертає `200 OK` із резервною порадою `RuleBasedClassifier`.
- **Поля відповіді (`200 OK`):**
  - `issue_id` (`integer`) — ідентифікатор заявки;
  - `suggestion` (`object`, `extra="forbid"`, `strict=True`, `str_strip_whitespace=True`):
    - `category`: `"frontend" | "backend" | "account" | "other"`
    - `priority`: `"low" | "medium" | "high"`
    - `summary`: `string` (`1..160` символів після обрізання, українською)
  - `source`: `"llm" | "mock" | "rule_based"` (визначає застосунок, а не провайдер);
  - `fallback_used`: `boolean` (`false` за успішної відповіді провайдера; `true` при резервній пораді чи `provider=disabled`);
  - `error_code`: `null | "timeout" | "invalid_output" | "unavailable" | "disabled"`;
  - `needs_review`: `boolean` (завжди `true`);
  - `retrieved_card_ids`: `list[string]` — ідентифікатори карток (`C-ACCOUNT`, `C-BACKEND`, `C-FRONTEND`, `C-OTHER`), тексти яких фактично передано провайдеру (порожній список `[]`, якщо провайдеру не передавалися картки);
  - `latency_ms`: `integer >= 0` — виміряний час обробки в мілісекундах.
- **Коди відповідей:** `200 OK`, `404 Not Found`, `422 Unprocessable Entity` (нецілочисельний або `<= 0` path `id`).
- **Приклад успішної відповіді (`200 OK`, `provider=mock`):**
```json
{
  "issue_id": 1,
  "suggestion": {
    "category": "backend",
    "priority": "high",
    "summary": "API повертає помилку 500. Жоден користувач не може створити заявку."
  },
  "source": "mock",
  "fallback_used": false,
  "error_code": null,
  "needs_review": true,
  "retrieved_card_ids": ["C-BACKEND"],
  "latency_ms": 2
}
```
- **Приклад резервної відповіді (`200 OK`, `fallback` після пошкодженого JSON):**
```json
{
  "issue_id": 1,
  "suggestion": {
    "category": "frontend",
    "priority": "low",
    "summary": "Колір рамки кнопки відрізняється від макета. Кнопка та всі інші функції працюють."
  },
  "source": "rule_based",
  "fallback_used": true,
  "error_code": "invalid_output",
  "needs_review": true,
  "retrieved_card_ids": ["C-FRONTEND"],
  "latency_ms": 3
}
```
- **Приклад помилки (`404 Not Found` — неіснуюча заявка):**
```json
{
  "detail": "Issue not found"
}
```
