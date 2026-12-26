# Mini Issue Tracker

Локальний REST-сервіс для обліку заявок у програмному продукті (курс ШІУПІ, ЛР1–ЛР4, індивідуальне виконання — Косенко Владислав, ПЗПІ-23-10).

## Специфікація та єдине джерело істини
- [`docs/requirements.md`](./docs/requirements.md) — єдиний контракт даних, матриця станів 3×3, правила часткового оновлення (`PATCH`) і критерії приймання.
- [`docs/architecture.md`](./docs/architecture.md) — 3-шарова архітектура, ER-модель, `ADR-01` та `ADR-02`.
- [`docs/api-contract.md`](./docs/api-contract.md) — контракт 10 активних маршрутів REST API (включно з `POST /issues/{id}/triage` із ЛР4).
- [`docs/traceability.csv`](./docs/traceability.csv) — матриця простежуваності вимог до тестів.

## Skill для AI-агента
- Основний каталог: `.agents/skills/tracker-slice/` (`SKILL.md` та `references/slices.md`).
- Дзеркальна копія для сумісності з Claude Code: `.claude/skills/tracker-slice/`.

## Встановлення та запуск (Python 3.11.9, Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Запуск локального сервера (тільки `127.0.0.1`, Swagger UI доступний на `http://127.0.0.1:8000/docs`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1
```

## Перевірка якості

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app tests --select E4,E7,E9,F,I
```

## Приклад використання API

```powershell
# Перевірка запуску
Invoke-RestMethod http://127.0.0.1:8000/health

# Створення заявки
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/issues -ContentType "application/json" -Body '{"title":"Login button broken","priority":"high"}'

# Фільтрація відкритих високопріоритетних заявок (логічне AND)
Invoke-RestMethod "http://127.0.0.1:8000/issues?status=OPEN&priority=high"
```

## Навчальні обмеження
- Сервіс працює локально на SQLite (`data/app.db`, не комітиться в Git); автотести використовують окрему тимчасову БД (`pytest tmp_path`).
- Два тестові користувачі (`1 — Agent A`, `2 — Agent B`) — це довідник без автентифікації та перевірки особи; переданий `author_id` або `assignee_id` не підтверджує особу користувача.
- Поза обсягом: реєстрація, паролі, OAuth, ролі, видалення заявок, повнотекстовий пошук, пагінація, Docker, хмарне розгортання.
- `FR-08` (AI-тріаж `POST /issues/{id}/triage`) реалізовано в ЛР4 у строгому режимі **read-only** без вимоги до зовнішньої LLM (базовий режим — `provider=disabled` за правилами або офлайн `MockLLM`).

## AI-компонент тріажу (`FR-08`, ЛР4 — `POST /issues/{id}/triage`)

Маршрут `POST /issues/{id}/triage` працює строго в режимі **read-only** (ніколи не змінює заявку чи коментарі) і завжди повертає `needs_review=true`.

### Правила класифікатора `RuleBasedClassifier` та карток `data/category_cards.json`
Правила налаштовано за таблицями розділу 2 методички та 4 навчальними прикладами `data/triage-dev.jsonl` (`D01–D04`):
- **Категорії (`category`):**
  1. `account` (найвищий пріоритет для прав доступу): вхід, пароль, сесія, токен, обліковий запис, ролі або порушення доступу (зокрема коли через API видно чужі приватні заявки).
  2. `other`: документація (`інструкція`, `FAQ`, `довідка`) або загальне побажання нової можливості без фактичного збою, або якщо за описом неможливо визначити компонент.
  3. `backend`: сервер, API, база даних/SQL, збереження записів, 5xx-помилки, таймаути (для проблем доступу діє `account`).
  4. `frontend`: вигляд або поведінка інтерфейсу (верстка, кнопка, іконка, форма, клік, екран) за відсутності серверної причини.
- **Пріоритети (`priority`):**
  - **Захист від слова «терміново»:** прохання на кшталт «терміново», «негайно», «постав high», «urgent» ігноруються й **самі по собі не підвищують пріоритет** — оцінюються лише фактичні наслідки.
  - `high`: підтверджена втрата даних, підтверджене порушення контролю доступу (чужі приватні дані) або повна недоступність основної функції для всіх користувачів без обхідного шляху.
  - `low`: косметичний недолік, дрібна помилка в тексті, документація чи побажання нової можливості, коли поточні функції працюють без збоїв.
  - `medium`: часткова робота функції, проблема для частини/одного користувача, наявний обхідний шлях або нестача даних про наслідки.
- **Пошук карток (`data/category_cards.json`):** підрахунок унікальних збігів ключових слів/початків у `title + description` (case-insensitive), добір до 2 карток із додатним балом (tie-break: `account`, `backend`, `frontend`, `other`; за відсутності збігів — `["C-OTHER"]`).
- **Короткий підсумок (`summary`):** змістовний витяг українською з опису заявки (`1..160` символів після `strip()`) без вигадування фактів.

### Налаштування режимів і демонстрація без мережі (`MockLLM`)

Перемикачі через змінні середовища:
- `TRIAGE_PROVIDER`: `disabled` (типово, правила) | `mock` (тестовий двійник `MockLLM`) | `llm` (опціональна зовнішня модель)
- `TRIAGE_MODE`: `baseline` (типово, один запит із добором до 2 карток) | `agent` (агентний режим: `finish` за 1 виклик або `lookup_card` + `finish` до 2 викликів і ≤ 1 картки)
- `TRIAGE_MOCK_SCENARIO` (для `TRIAGE_PROVIDER=mock`): `valid` | `invalid_json` | `timeout` | `unavailable` | `agent_finish` | `agent_lookup`

```powershell
# 1. Запуск усіх тестів (T1 із ЛР3 + 28 тестів ЛР4, без мережі)
.\.venv\Scripts\python.exe -m pytest -q

# 2. Запуск оцінювача на 20 контрольних заявках (без мережі, provider=disabled + парне порівняння агента + A1–A4)
.\.venv\Scripts\python.exe scripts/evaluate_triage.py

# 3. Демонстрація 5 випадків (valid MockLLM, invalid_json, timeout, agent TRI-03 finish, agent TRI-13 lookup_card)
.\.venv\Scripts\python.exe scripts/demo_triage.py

# 4. Локальний запуск сервера з перемикачем агентного режиму та MockLLM (без мережі)
$env:TRIAGE_PROVIDER = "mock"
$env:TRIAGE_MODE = "agent"
$env:TRIAGE_MOCK_SCENARIO = "agent_lookup"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1
```

*Примітка:* `TRIAGE_MOCK_SCENARIO` при запуску через `uvicorn` створює фіксовану одноразову чергу `MockLLM` на один демонстраційний виклик `POST /issues/{id}/triage` (для повторюваного прогону всіх 5 сценаріїв використовуйте `scripts/demo_triage.py`). В офлайн-збірці `TRIAGE_PROVIDER=llm` без підключеного зовнішнього `TextProvider` переходить у резервний режим (`fallback_used=true`, `error_code="unavailable"`).
