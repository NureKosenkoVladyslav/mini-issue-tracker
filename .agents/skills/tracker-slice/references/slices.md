# Зрізи Mini Issue Tracker

Усі правила даних, переходів, `PATCH` і HTTP-кодів беруться лише з `docs/` за посиланнями нижче без копіювання тексту контракту.

## A. Створення й читання
- **Код (`app/`):** `app/schemas.py`, `app/service.py`, `app/routes.py`, `app/database.py`
- **Тести (`tests/`):** `tests/conftest.py`, `tests/test_issues.py`
- **Читати в `docs/api-contract.md`:** §1, §3.3 (`POST /issues`), §3.4 (`GET /issues` без фільтрів), §3.5 (`GET /issues/{id}`)
- **Критерії в `docs/requirements.md`:** §4 `US-01` (`AC-01-01`–`AC-01-03`), `US-02` (`AC-02-01`, `AC-02-03` 404), `US-07` (`AC-07-01`), §5.2, §9.2
- **Сценарії:** `T01`, `T02`, `T03`, `T13`

## B. Зміни й стани
- **Код (`app/`):** `app/schemas.py`, `app/service.py`, `app/routes.py`, `app/database.py`
- **Тести (`tests/`):** `tests/test_issues.py`
- **Читати в `docs/api-contract.md`:** §1, §3.6 (`PATCH /issues/{id}`), §3.7 (`PATCH /issues/{id}/status`)
- **Критерії в `docs/requirements.md`:** §4 `US-03` (`AC-03-01`–`AC-03-03`), `US-04` (`AC-04-01`–`AC-04-03`), `US-05` (`AC-05-01`–`AC-05-02`), `US-07` (`AC-07-02`), §6 (матриця 3×3 та `CLOSED`), §7 (правила `PATCH` і 5-крокова атомарність)
- **Сценарії:** `T07`, `T08`, `T09`, `T10`, `T14`

## C. Коментарі
- **Код (`app/`):** `app/schemas.py`, `app/service.py`, `app/routes.py`, `app/database.py`
- **Тести (`tests/`):** `tests/test_comments.py`
- **Читати в `docs/api-contract.md`:** §1, §3.8 (`POST /issues/{id}/comments`), §3.9 (`GET /issues/{id}/comments`)
- **Критерії в `docs/requirements.md`:** §4 `US-06` (`AC-06-01`–`AC-06-02`), §5.3, §6.2 (дозволено для `CLOSED`), §9.2
- **Сценарії:** `T11`, `T12`

## D. Фільтри
- **Код (`app/`):** `app/schemas.py`, `app/filters.py`, `app/service.py`, `app/routes.py`
- **Тести (`tests/`):** `tests/test_filters.py`, `tests/test_issues.py`
- **Читати в `docs/api-contract.md`:** §1, §3.4 (`GET /issues`, query-параметри `status` і `priority`)
- **Критерії в `docs/requirements.md`:** §4 `US-02` (`AC-02-02`, `AC-02-03` 422), §9.2
- **Сценарії:** `T04`, `T05`, `T06`

## E. Рекомендація FR-08 (ЛР4)
- **Код (`app/`):** `app/triage.py`, `app/schemas.py`, `app/routes.py`, `app/main.py`
- **Дані (`data/`):** `data/category_cards.json`
- **Тести (`tests/`):** `tests/test_triage.py`
- **Читати в `docs/api-contract.md`:** §1, §3.10 (`POST /issues/{id}/triage`)
- **Критерії в `docs/requirements.md`:** §4 `US-08` (`AC-08-01`–`AC-08-04`), `NFR-05`
- **Правила безпеки зрізу:** маршрут і сервіс тріажу працюють строго в режимі read-only (незмінність `issues` і `comments` перевіряється повторним `GET`), обмеження розміру сирої відповіді `<= 4096` байтів UTF-8 до `json`/Pydantic, вимкнені автоповтори, агент викликає провайдера не більше 2 разів і читає не більше 1 дозволеної картки.
