# Звіт до Лабораторної роботи №3: Тестування, діагностика та виправлення дефектів

- **Проєкт:** `Mini Issue Tracker`
- **Виконавець:** Косенко Владислав, група ПЗПІ-23-10 (індивідуальне виконання за погодженням із викладачем)
- **Дата:** 2026-12-25
- **Режим експерименту:** відкритий експеримент (усі картки та патчі `M1–M3` підготовлено й перевірено виконавцем у трьох незалежних git-гілках від одного коміту `R0`).
- **Середовище:** Python `3.11.9`, `pytest 9.2.0`, `pytest-cov 7.1.0`, `ruff 0.17.8`, `bandit 1.9.4`.
- **Ключові Git-версії:**
  - `lab02-implemented` / `R0` (і базовий набір `T0`): **`14b4fae`**
  - Заморожений розширений набір `T1` (до першого прогону на мутаціях): **`bf579c3`**
  - Гіпотези щодо `M1` і `M3` (до розбору з AI): **`d1601c6`** ([`docs/hypotheses-lr3.md`](./hypotheses-lr3.md))
  - Експериментальні гілки (3 незалежні копії від `R0 = 14b4fae` поза `main`): `exp/m1-reopen` (`2ae6915` → фікс `8238a2f`), `exp/m2-partial-patch` (`a454942`), `exp/m3-sql-apostrophe` (`bdb2a14` → фікс `2e7e657`)
  - Фінальний тег: **`lab03-verified`** (фіксується на фінальному перевіреному коміті `main` після підтвердження виконавця)

---

## 1. Підсумкова таблиця метрик (`T0` vs `T1` на спільному коді `R0 = 14b4fae`)

Вихідні тести `T0` пройшли на `R0` (`14b4fae`) на 100% без виявлених реальних дефектів у базовій реалізації ЛР2 (тож `R0 = lab02-implemented`). Усі вимірювання виконано на ізольованих файлових БД у `tmp_path` (`data/app.db` не зачіпався).

| Метрика | `T0` з ЛР2 (`14b4fae`) | `T1` після доповнення (`bf579c3`) | Джерело |
| --- | --- | --- | --- |
| Пройдено / зібрано `pytest` на `R0` | `99 / 99` | `107 / 107` | Логи запуску на `14b4fae` |
| Покриття рядків `app/` на `R0` | `330 / 339` (`97.35%`) | `330 / 339` (`97.35%`) | `reports/lr3/coverage-t0.json`, `coverage-t1.json` |
| Покриття гілок `app/` на `R0` | `56 / 62` (`90.32%`) | `56 / 62` (`90.32%`) | `reports/lr3/coverage-t0.json`, `coverage-t1.json` |
| Комбіноване покриття `--cov-branch` | `96.26%` (`96%`) | `96.26%` (`96%`) | `coverage-t0.json`, `coverage-t1.json` |
| Виявлено мутацій / придатних (`MS(T)`) | **`2 / 3` (`66.7%`)** | **`3 / 3` (`100.0%`)** | `reports/lr3/mutation-matrix.csv` |
| Час повного прогону `pytest -q` на `R0` | `13.85 s` (`12.11 s` з `--cov`) | `9.86 s` (`10.70 s` з `--cov`) | Локальний запуск на Windows *(коливання ~10–14 с у межах фонового навантаження ОС)* |
| Сценарії за контрактом ЛР1 | Збережено без змін усі `T01–T14` (зокрема `T02` межі `title`, `T06` перетин фільтрів, `T07–T08` `PATCH`/`null`/виконавець, `T09–T10` усі 9 пар статусів у `test_status_transition_matrix_3x3`), `test_filters.py`, `health`/`users` (99 випадків) | Додано +8 випадків: апостроф у `title` і `body` (`AC-01-01`, `AC-06-01`), атомарний `PATCH` `medium→high` + `assignee_id=999` (`AC-03-02`, `AC-07-02`), явний `assignee_id=null` у `POST` (`FR-05`), path `id` `0/-1/abc` (`AC-02-03`), порядок Варіанту А у `POST /comments` (`AC-06-02`), мінімальна довжина `1` у коментарі (`AC-06-02`), повний рестарт із `CLOSED` і 2 коментарями + відсутність `"comments"` у `GET /issues/{id}` (`AC-07-01`, `AC-02-01`) | `tests/test_student_scenarios.py`, `tests/test_ai_generated.py`, [`docs/traceability.csv`](./traceability.csv) |

**Ключове спостереження:** покриття рядків (`97.35%`) і гілок (`90.32%`) між `T0` і `T1` **не змінилося** (оскільки залишилися лише захисні гілки на кшталт `rollback` у `open_connection` і `row is None` після `INSERT`/`UPDATE`), але сила виявлення дефектів зросла з **`66.7%` до `100.0%`**. Це наочно показує, що саме якість тестових оракулів (апостроф у `title`), а не голий відсоток покриття рядків, виявляє порушення безпечної параметризації SQL.

---

## 2. Походження тестів `T1`: власні сценарії та оцінка `T_AI`

### 2.1. Власні сценарії студента (`tests/test_student_scenarios.py`, зафіксовано до мутацій)

1. **`test_student_full_state_and_comments_survive_restart`**
   - **Критерій приймання (AC):** `US-07 / AC-07-01`, `US-02 / AC-02-01`, `US-06 / AC-06-01`.
   - **Given:** порожня ізольована БД `tmp_path` та екземпляр `create_app(db_path)`.
   - **When:** створюється заявка, призначається виконавець `1`, виконуються переходи `OPEN → IN_PROGRESS → CLOSED`, додаються 2 коментарі від авторів `1` і `2`, застосунок зупиняється та створюється повторно на тому самому файлі БД.
   - **Then:** після перезапуску `GET /issues/{id}` повертає `200 OK` (`status == "CLOSED"`, `assignee_id == 1`, ключ `"comments"` відсутній), а `GET /issues/{id}/comments` повертає `200 OK` з обома коментарями у порядку створення (`author_id`: `1 → 2`).
   - **Чому `T0` цього не перевіряв:** `T13` у `T0` перевіряв лише збереження однієї `OPEN`-заявки без зміни статусу, без коментарів і без перевірки відсутності вкладеного ключа `"comments"` у `GET /issues/{id}`.
2. **`test_student_issue_creation_order_tiebreaker_and_apostrophe_in_title`**
   - **Критерій приймання (AC):** `US-01 / AC-01-01`, `US-02 / AC-02-01`, `FR-01`, `FR-07` (§9.2 `id ASC`).
   - **Given:** порожня ізольована БД `tmp_path`.
   - **When:** поспіль створюються заявки `"Save button"` і `"O'Brien"` та читаються через `GET /issues/{id}` і `GET /issues`.
   - **Then:** обидва `POST /issues` повертають `201 Created`, `GET /issues/{id}` відтворює `"Save button"` і `"O'Brien"` без змін, а `GET /issues` зберігає детермінований порядок `id ASC`.
   - **Чому `T0` цього не перевіряв:** у `T0` не було жодного тесту з прямим апострофом `'` у `title` заявки.

### 2.2. Оцінка первинного пакета `T_AI` (`reports/lr3/t-ai-draft.txt`, 7 тестів, `AI-10`)

Сирий текст першої відповіді AI збережено без змін у [`reports/lr3/t-ai-draft.txt`](../reports/lr3/t-ai-draft.txt) поза текою `tests/`. Оцінка кожного тесту проти оракулів `docs/requirements.md`:

| Тест із `t-ai-draft.txt` | AC | Рішення | Походження в `T1` | Причина |
| --- | --- | --- | --- | --- |
| `test_create_issue_preserves_straight_apostrophe_in_title` | `AC-01-01` | **`змінено`** | `AI-modified` | AI об'єднав контрольну фразу й апостроф в один рядок (`"Save button bug reported by O'Brien"`). Посилено оракул: додано окремий контрольний `POST "Save button"` + `GET`, а для `"  O'Brien  "` додано перевірки `status == "OPEN"` та `created_at.endswith("Z")`. |
| `test_patch_issue_is_atomic_on_unknown_assignee` | `AC-03-02`, `AC-07-02` | **`прийнято`** | `AI-accepted` | Точно відповідає AC: перевіряє `before` через `GET`, надсилає змішаний `PATCH` (`priority="high"`, `assignee_id=999` → `422`), перечитує через `GET` обидва поля (`medium`, `1`) і весь об'єкт. |
| `test_create_issue_with_explicit_null_assignee` | `AC-01-01`, `FR-05` | **`прийнято`** | `AI-accepted` | Не дублює `T0` (у `T0` поле `assignee_id` лише опускалося, а не передавалося явно як `null` у `POST /issues`); перечитує через `GET`. |
| `test_invalid_issue_id_path_returns_422_for_issue_and_comments_endpoints` | `AC-02-03`, `FR-06` | **`прийнято`** | `AI-accepted` | Закриває прогалину `T0` щодо path `id` (`0`, `-1`, `"abc"`) для `GET /issues/{id}` і маршрутів коментарів; перечитує існуючу заявку на відсутність побічних ефектів. |
| `test_create_comment_variant_a_validation_order_for_missing_issue` | `AC-06-02` | **`прийнято`** | `AI-accepted` | Перевіряє порядок Варіанту А для коментарів (`author_id=99` на неіснуючій заявці → `404` до перевірки `users`, `author_id=0` → `422` на схемі) — у `T0` не перевірялося. |
| `test_create_comment_min_length_after_strip_and_apostrophe_body` | `AC-06-01`, `AC-06-02` | **`прийнято`** | `AI-accepted` | Закриває мінімальну межу `1` символ після `strip` (`"  !  "` → `"!"`) і збереження апострофа `"O'Brien's fix"` у коментарях із перевіркою порядку `GET`. |
| `test_patch_issue_with_apostrophe_is_atomic_and_get_excludes_comments` | `AC-02-01`, `AC-03-01` | **`відхилено`** | — (не включено) | Надлишковий дубль: змішаний `PATCH` із `assignee_id=999` уже перевірено в тесті #2, а відсутність `"comments"` у `GET /issues/{id}` — у студентському `test_student_scenarios.py`. |

**Склад `T1` (`107` випадків):** `99` успадковано з `T0` + `5` `AI-accepted` + `1` `AI-modified` + `2` написані студентом (`test_student_scenarios.py`).

**Пояснення одного AI-тесту своїми словами (`test_patch_issue_is_atomic_on_unknown_assignee`):** тест спочатку створює відкриту заявку з пріоритетом `medium` і відомим виконавцем `assignee_id=1` та знімає еталонний знімок через `GET /issues/{id}`. Далі він надсилає одним запитом `PATCH /issues/{id}` валідну зміну `priority="high"` разом із невідомим виконавцем `assignee_id=999` і перевіряє статус `422`. Після цього тест обов'язково перечитує заявку повторним `GET /issues/{id}` і звіряє, що `priority` залишився `medium`, `assignee_id` залишився `1`, а весь об'єкт не змінився — саме цей повторний `GET` ловить дефект часткового запису `M2`.

---

## 3. Матриця виявлення контрольованих мутацій (`T0` і `T1` × `M1–M3`)

Кожну мутацію створено як незалежну git-гілку від `R0 = 14b4fae`, підтверджено окремим контрольним запитом до прогонів, після чого на тих самих файлах застосунку прогнано заморожені `T0` (`14b4fae`) і `T1` (`bf579c3`). Повні логи — у `reports/lr3/t0-on-m*.log`, `t1-on-m*.log` та [`reports/lr3/mutation-matrix.csv`](../reports/lr3/mutation-matrix.csv).

| Версія (гілка, коміт) | Контрольна перевірка | Виявив `T0` (`14b4fae`)? | Виявив `T1` (`bf579c3`)? | Доказ у протоколі |
| --- | --- | --- | --- | --- |
| **`M1`** (`exp/m1-reopen`, `2ae6915`) — повторне відкриття `CLOSED → OPEN` | `CLOSED→OPEN` → `200`, `GET` → `OPEN` | **Так** (`1 failed, 98 passed`) | **Так** (`1 failed, 106 passed`) | Успадкований `T10` (`test_status_transition_matrix_3x3[CLOSED-OPEN-409]`): `assert 200 == 409` (`t0-on-m1.log`, `t1-on-m1.log`) |
| **`M2`** (`exp/m2-partial-patch`, `a454942`) — частковий `PATCH` до перевірки `assignee_id` | `before: medium, 1` → `PATCH 422` → `after: high, 1` | **Так** (`2 failed, 97 passed`) | **Так** (`3 failed, 104 passed`) | У `T0`: `test_patch_issue_validation_errors_are_atomic[payload14]` (`medium, 1` → `PATCH 422` → `GET: low, 1`) і `test_rejected_requests_preserve_data_integrity` (`medium, 1` → `PATCH 422` → `GET: high, 1`); у `T1` додатково: `test_patch_issue_is_atomic_on_unknown_assignee` (`medium, 1` → `PATCH 422` → `GET: high, 1`) (`t0-on-m2.log`, `t1-on-m2.log`) |
| **`M3`** (`exp/m3-sql-apostrophe`, `bdb2a14`) — SQL-інтерполяція `title` | `Save button` → `201`, `O'Brien` → `500` | **Ні** (`99 passed`) | **Так** (`2 failed, 105 passed`) | `test_create_issue_preserves_straight_apostrophe_in_title` і `test_student_issue_creation_order_tiebreaker_and_apostrophe_in_title`: `sqlite3.OperationalError: near "Brien": syntax error` на `app/database.py:105` (`t1-on-m3.log`) |
| **Mutation Score `MS(T)`** | Придатних мутацій: `3` | **`2 / 3 = 66.7%`** | **`3 / 3 = 100.0%`** | `T1` закрив сліпу зону `T0` щодо апострофа в `title` (`+33.3 п.п.`) |

---

## 4. Картки дефектів (`M1`, `M2`, `M3`) та цикл `fail → fix → pass`

### Картка `M1` — Помилкове повторне відкриття `CLOSED → OPEN` (виправлено зі Skill `tracker-slice v1`)
- **Версії:** дефект `2ae6915` → виправлення `8238a2f` (`exp/m1-reopen`, патчі: [`m1-mutation.patch`](../reports/lr3/m1-mutation.patch), [`m1-fix.patch`](../reports/lr3/m1-fix.patch)).
- **FR / AC:** `FR-04`, `US-04 / AC-04-02`, матриця 3×3 (`docs/requirements.md` §6.1).
- **Симптом до патча:** `tests/test_issues.py::test_status_transition_matrix_3x3[CLOSED-OPEN-409]` (`T10`) впав на `R0` проходив, на `M1` дав `AssertionError: assert 200 == 409` (`PATCH /issues/{id}/status` повернув `200`, повторний `GET` — `OPEN`).
- **Власна гіпотеза (до AI, коміт `d1601c6`):** у `app/service.py:31` у `ALLOWED_STATUS_TRANSITIONS["CLOSED"]` зайво присутнє `"OPEN"`.
- **Застосування Skill:** Skill `tracker-slice` **v1**, **зріз B**, **агентний режим** (`AI-11`). Висновок AI повністю підтвердив гіпотезу й зіставив її з §6.1 контракту; змінено 1 рядок лише в `app/service.py` (`"CLOSED": frozenset({"CLOSED"})`), без змін у `tests/` та без `skip`.
- **Результат після патча (`8238a2f`):**
  - Цільовий `T10` (`CLOSED-OPEN-409`, перевіряє `409` і статус `CLOSED` у повторному `GET`): `1 passed in 0.23s`.
  - Повний `T1` (прогін 1 і повторний прогін 2): **`107 passed` (`11.56s`)** та **`107 passed` (`8.96s`)**; `ruff`: `All checks passed!`.

### Картка `M2` — Часткове збереження після відхиленого `PATCH` (виявлення та аналіз атомарності)
- **Версія:** `a454942` (`exp/m2-partial-patch`, патч [`m2-mutation.patch`](../reports/lr3/m2-mutation.patch), лог [`t1-on-m2.log`](../reports/lr3/t1-on-m2.log)).
- **FR / AC:** `FR-03`, `FR-05`, `FR-07`, `US-03 / AC-03-02`, `US-07 / AC-07-02`.
- **Фактичні значення (`test_patch_issue_is_atomic_on_unknown_assignee`):**
  - **До `PATCH` (`GET`):** `priority = "medium"`, `assignee_id = 1`.
  - **Відповідь `PATCH {"priority": "high", "assignee_id": 999}`:** `422 Unprocessable Entity`.
  - **Після `PATCH` (повторний `GET`):** `priority = "high"` *(порушення атомарності!)*, `assignee_id = 1`.
- **Пояснення, чому `422` недостатньо і як забезпечити атомарність:** самого коду `422` недостатньо, бо сервіс може встигнути записати частину полів (`priority`) у SQLite до того, як перевірить `assignee_id` і поверне помилку — виявити такий дефект можна лише **повторним `GET /issues/{id}`** з порівнянням обох полів. Щоб гарантувати атомарність, у `app/service.py::patch_issue` (як у `R0`) усі перевірки (`schemas` → `404` → `CLOSED 409` → `user_exists 422`) виконуються **до** єдиного `UPDATE` у межах однієї транзакції (а при будь-якому винятку під час запису `open_connection` виконує `conn.rollback()`).

### Картка `M3` — Безпечне збереження назви заявки з апострофом (SQL-варіант)
- **Версії:** дефект `bdb2a14` → виправлення `2e7e657` (`exp/m3-sql-apostrophe`, патчі: [`m3-mutation.patch`](../reports/lr3/m3-mutation.patch), [`m3-fix.patch`](../reports/lr3/m3-fix.patch)).
- **FR / AC:** `FR-01`, `FR-07`, `US-01 / AC-01-01`.
- **Симптом до патча:** `POST {"title": "Save button"}` повертав `201` і точний рядок у `GET`, а `POST {"title": "O'Brien"}` у тестах `test_create_issue_preserves_straight_apostrophe_in_title` і `test_student_issue_creation_order_tiebreaker_and_apostrophe_in_title` падав із `sqlite3.OperationalError: near "Brien": syntax error` (`app/database.py:105`).
- **Власна гіпотеза (до AI, коміт `d1601c6`):** у `app/database.py::insert_issue` `title` підставляється через f-string `VALUES ('{title}', ...)` замість параметра `?`.
- **Висновок AI та патч (`AI-12`, `2e7e657`):** гіпотезу підтверджено; повернуто статичний SQL `"VALUES (?, ?, ?, ?, ?, ?);"` із передаванням `title` першим елементом кортежу параметрів `(title, description, status, priority, assignee_id, created_at)` (2 рядки в `app/database.py`, тести без змін).
- **Результат після патча (`2e7e657`):**
  - Цільові тести з апострофом (`-k "apostrophe"`): **`3 passed in 0.43s`** (`Save button` і `O'Brien` точно збігаються в `GET /issues/{id}`).
  - Повний `T1` (прогін 1 і повторний прогін 2): **`107 passed` (`9.10s`)** та **`107 passed` (`18.22s`)**; `ruff`: `All checks passed!`.

---

## 5. Аналіз безпеки (`Bandit`) та реєстр тверджень AI і сканера

### 5.1. Порівняння звітів Bandit (`bandit 1.9.4`, однакові параметри `-r app -f json`)

| Версія коду | Файл звіту | Код виходу | Знахідки | Аналіз і рішення |
| --- | --- | --- | --- | --- |
| `R0` (`14b4fae`) | [`reports/lr3/bandit-r0.json`](../reports/lr3/bandit-r0.json) | `0` | `0` | Усі SQL-запити параметризовані (`?`), `assert` у `app/` відсутні. |
| `M3` (`bdb2a14`) | [`reports/lr3/bandit-m3.json`](../reports/lr3/bandit-m3.json) | `1` | `1` (`B608`, Severity: Medium, Confidence: Low, `app\database.py:102`) | `Possible SQL injection vector through string-based query construction` — точно вказує на f-string `VALUES ('{title}', ...)` у `insert_issue`. **Підтверджено** оглядом коду й тестом з апострофом → виправлено в `2e7e657`. |
| `M3` fixed (`2e7e657`) | [`reports/lr3/bandit-m3-fixed.json`](../reports/lr3/bandit-m3-fixed.json) | `0` | `0` | `B608` повністю усунуто, 0 попереджень; огляд `app/database.py` підтверджує зв'язування всіх значень через драйвер `sqlite3` (`?`). |

**Що показав кожен інструмент окремо:** тест із `"O'Brien"` довів поведінкову коректність збереження конкретної допустимої назви з апострофом; ручний огляд `app/database.py` підтвердив механізм параметризованого зв'язування `?` в усіх запитах; сканер `Bandit` автоматично виявив небезпечне конструювання SQL (`B608`) на `M3` і підтвердив відсутність відомих статичних патернів на `R0` та виправленій `M3` (водночас 0 попереджень сканера саме по собі не доводить повної безпеки без огляду коду й тестів).

**Перевірка 5 меж безпеки Mini Issue Tracker:**
1. *Апостроф у назві:* `201`, точний `GET` (`O'Brien`), параметризований `?` підтверджено в коді.
2. *Надмірний/невірний вхід:* задовгі тексти, зайві поля, невірний регістр/enum і невідомі ID відхиляються з `422`, повторний `GET` підтверджує збереження попередніх даних.
3. *Межі довіри:* `author_id`/`assignee_id` — тестовий довідник, а не автентифікація; сервіс локальний.
4. *Секрети й логи:* у git-файлах немає токенів, `.env`, `*.db` чи листування; API повертає лише `{"detail": ...}` без SQL/traceback.
5. *Ізоляція тестів:* кожен тест має окрему БД у `tmp_path`; усі мутації виконано в окремих гілках/worktree поза `main`.

### 5.2. Реєстр тверджень AI та сканера (Крок 11)

| Джерело | Версія коду | Твердження | Статус | Доказ |
| --- | --- | --- | --- | --- |
| Сканер `Bandit 1.9.4` | `M3` (`bdb2a14`) | `B608` на `app\database.py:102`: можлива SQL-ін'єкція через формування рядка запиту | **Підтверджено (`TP`)** | Огляд `insert_issue` (f-string `VALUES ('{title}', ...)`) + падіння обох тестів із `"O'Brien"` (`sqlite3.OperationalError`) |
| AI (`AI-11`, Skill `v1`) | `M1` (`2ae6915`) | Причина падіння `T10` — зайве `"OPEN"` у `ALLOWED_STATUS_TRANSITIONS["CLOSED"]` (`app/service.py:31`) | **Підтверджено (`TP`)** | Патч `8238a2f` (`-1/+1` рядок) перевів `T10` із `fail` у `pass` (`409`, `GET` → `CLOSED`), повний `T1` двічі дав `107 passed` |
| AI (`AI-12`) | `M3` (`bdb2a14`) | Причина падіння `"O'Brien"` і `B608` — f-string інтерполяція `title` у `insert_issue` (`app/database.py:100–108`) | **Підтверджено (`TP`)** | Патч `2e7e657` (`-2/+2` рядки) перевів обидва тести в `pass`, повний `T1` двічі `107 passed`, `bandit-m3-fixed.json` → `0 issues` |
| AI (`AI-10`, `T_AI` #1–#6) | `R0` (`14b4fae`) | 6 запропонованих тестів закривають реальні прогалини `T0` відповідно до AC ЛР1 | **Підтверджено (`TP` × 6)** | Звірка кожного оракула з `docs/requirements.md`; усі 6 тестів проходять на `R0` (1 додатково посилено окремим контролем `"Save button"`), тест #1 ловить `M3`, тест #2 ловить `M2` |
| AI (`AI-10`, `T_AI` #7) | `R0` (`14b4fae`) | Тест #7 (`test_patch_issue_with_apostrophe_is_atomic_and_get_excludes_comments`) потрібний як окремий новий сценарій | **Спростовано (`FP` як унікальна прогалина — дубль)** | Перевірено проти `test_student_scenarios.py` та тесту #2: обидві перевірки дублювалися, тому тест відхилено |

**Точність тверджень `TP / (TP + FP)` окремо за джерелами:**
- **Сканер (`Bandit`):** `1 / (1 + 0) = 100.0%` (`0` неперевірених).
- **AI (разом за всіма зверненнями ЛР3):** `(2 + 6) / (2 + 6 + 1) = 8 / 9 = 88.9%` (`0` неперевірених), у тому числі:
  - AI-діагностика дефектів (`AI-11`, `AI-12`): `2 / (2 + 0) = 100.0%`;
  - AI-генерація тестів (`AI-10`, унікальна цінність): `6 / (6 + 1) = 85.7%` (усі 7 мали коректні оракули за контрактом, але 1 відхилено через дублювання).

---

## 6. Інтеграція, самоперевірка, артефакти, обмеження та внесок

- **Інтеграційна гілка `main`:** містить незмінну бізнес-логіку `R0` (реальних дефектів у `R0` не виявлено), заморожений розширений набір `T1` (`107` тестів), [`docs/hypotheses-lr3.md`](./hypotheses-lr3.md), [`docs/lab-03.md`](./lab-03.md), оновлений [`docs/traceability.csv`](./traceability.csv), [`docs/ai-log.md`](./ai-log.md), [`docs/self-review.md`](./self-review.md) та всі звіти/логи/патчі у `reports/lr3/` (`t-ai-draft.txt`, `coverage-t0.json`, `coverage-t1.json`, `bandit-r0.json`, `bandit-m3.json`, `bandit-m3-fixed.json`, `mutation-matrix.csv`, `t0-on-m1..3.log`, `t1-on-m1..3.log`, `m1..3-mutation.patch`, `m1/m3-fix.patch`). Експериментальні мутації `M1–M3` та їхні виправлення збережено окремо у гілках `exp/m1-reopen`, `exp/m2-partial-patch`, `exp/m3-sql-apostrophe`.
- **Обмеження експерименту:** відкритий експеримент (виконавець бачив картки), оцінка сили тестів стосується саме трьох контрольованих мутацій, а не всіх можливих дефектів системи; індивідуальне виконання замінило командне рев'ю двоступеневою самоперевіркою (`docs/self-review.md`).
- **Внесок учасника:** Косенко Владислав (ПЗПІ-23-10) — початкові вимірювання `R0`/`T0`, написання власних сценаріїв `test_student_scenarios.py`, збереження й аудит `T_AI`, заморозка `T1`, підготовка та прогін 3 незалежних мутацій `M1–M3`, формулювання гіпотез до AI, фікси `M1` (зі Skill `v1`) і `M3`, аудит `Bandit` і реєстр висновків, фінальна самоперевірка.
