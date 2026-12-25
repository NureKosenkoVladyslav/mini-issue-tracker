# Гіпотези щодо дефектів `M1` і `M3` (ЛР3, до розбору з AI)

> Зафіксовано окремим комітом **до** передавання симптомів AI та застосування Skill `tracker-slice v1`. Згідно з правилами ЛР3 ці записи не змінюються заднім числом.

---

## Гіпотеза 1 (`M1`)

- **Дефект:** `M1` (експериментальна гілка `exp/m1-reopen`, коміт `2ae6915`)
- **Симптом (що побачив тест):** Тест `tests/test_issues.py::test_status_transition_matrix_3x3[CLOSED-OPEN-409]` (`T10`) впав на рядку `tests/test_issues.py:320` з `AssertionError: assert 200 == 409` (`PATCH /issues/{id}/status` із `{"status": "OPEN"}` для закритої заявки повернув `200 OK` замість `409 Conflict`, а повторний `GET /issues/{id}` показав статус `OPEN`).
- **Порушений критерій (AC):** `FR-04`, `US-04 / AC-04-02` та матриця переходів станів 3×3 у `docs/requirements.md` §6.1 (`CLOSED → OPEN` заборонений, має повертати `409 Conflict` без зміни збереженого статусу `CLOSED`).
- **Імовірна причина (файл, функція, рядок):** `app/service.py`, словник `ALLOWED_STATUS_TRANSITIONS` (рядок 31), що використовується у функції `update_issue_status` (рядок 143): у множину дозволених цільових станів для `"CLOSED"` помилково додано `"OPEN"` (`frozenset({"CLOSED", "OPEN"})` замість `frozenset({"CLOSED"})`).
- **Як це перевірити:** Прибрати `"OPEN"` із `ALLOWED_STATUS_TRANSITIONS["CLOSED"]` у `app/service.py`, повторно запустити `tests/test_issues.py::test_status_transition_matrix_3x3[CLOSED-OPEN-409]` і переконатися, що запит повертає `409 Conflict`, повторний `GET /issues/{id}` повертає `"CLOSED"`, а весь набір `T1` (`107` тестів) проходить двічі поспіль без зміни тестів.
- **Час запису:** `2026-12-25 21:23 +01:00`

---

## Гіпотеза 2 (`M3`)

- **Дефект:** `M3` (експериментальна гілка `exp/m3-sql-apostrophe`, коміт `bdb2a14`)
- **Симптом (що побачив тест):** Тести `tests/test_ai_generated.py::test_create_issue_preserves_straight_apostrophe_in_title` та `tests/test_student_scenarios.py::test_student_issue_creation_order_tiebreaker_and_apostrophe_in_title` успішно створили контрольну назву `"Save button"`, але впали під час `POST /issues` із назвою `"O'Brien"` на винятку `sqlite3.OperationalError: near "Brien": syntax error` (`app/database.py:105` у `insert_issue`).
- **Порушений критерій (AC):** `FR-01`, `FR-07`, `US-01 / AC-01-01` та вимога параметризованого SQL (`docs/architecture.md` §2): допустима назва з прямим апострофом має створюватися з `201 Created` і точно відтворюватися через `GET /issues/{id}`.
- **Імовірна причина (файл, функція, рядок):** `app/database.py`, функція `insert_issue` (рядки 100–108): значення `title` підставляється напряму в SQL-рядок через f-string (`VALUES ('{title}', ?, ?, ?, ?, ?)`) замість зв'язування параметром `?`, через що одинарний апостроф у `"O'Brien"` передчасно закриває SQL-літерал і ламає синтаксис запиту (а також створює ризик SQL-ін'єкції `Bandit B608`).
- **Як це перевірити:** Замінити інтерполяцію `'{title}'` на параметр `?` і передати `title` у кортежі параметрів `conn.execute(...)`, запустити обидва тести з апострофом і повний набір `T1` (`107` тестів) двічі поспіль, перевірити точний збіг `"O'Brien"` у `GET /issues/{id}` та перегенерувати звіт `bandit-m3-fixed.json` (очікується зникнення `B608`, 0 повідомлень).
- **Час запису:** `2026-12-25 21:23 +01:00`
