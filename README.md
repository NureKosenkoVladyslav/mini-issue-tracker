# Mini Issue Tracker

Локальний REST-сервіс для обліку заявок у програмному продукті (курс ШІУПІ, ЛР1–ЛР4, індивідуальне виконання — Косенко Владислав, ПЗПІ-23-10).

## Специфікація та єдине джерело істини
- [`docs/requirements.md`](./docs/requirements.md) — єдиний контракт даних, матриця станів 3×3, правила часткового оновлення (`PATCH`) і критерії приймання.
- [`docs/architecture.md`](./docs/architecture.md) — 3-шарова архітектура, ER-модель, `ADR-01` та `ADR-02`.
- [`docs/api-contract.md`](./docs/api-contract.md) — контракт 9 активних маршрутів REST API.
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
- `FR-08` (AI-тріаж) реалізується окремо в ЛР4.
