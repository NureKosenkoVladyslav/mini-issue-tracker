from __future__ import annotations

import json
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.database import fetch_issue_by_id
from app.service import IssueNotFoundError

TriageCategory = Literal["frontend", "backend", "account", "other"]
TriagePriority = Literal["low", "medium", "high"]
TriageSource = Literal["llm", "mock", "rule_based"]
TriageErrorCode = Literal["timeout", "invalid_output", "unavailable", "disabled"]
TriageProviderMode = Literal["disabled", "mock", "llm"]
TriageAlgorithmMode = Literal["baseline", "agent"]
CardId = Literal["C-ACCOUNT", "C-BACKEND", "C-FRONTEND", "C-OTHER"]

DEFAULT_CARDS_PATH = Path(__file__).resolve().parent.parent / "data" / "category_cards.json"
MAX_PROVIDER_RESPONSE_BYTES = 4096
PROMPT_VERSION = "lr4-v1"

CATEGORY_ORDER: dict[str, int] = {
    "account": 0,
    "backend": 1,
    "frontend": 2,
    "other": 3,
}

PRIORITY_RULES_TEXT = (
    "Правила визначення пріоритету:\n"
    "- high: підтверджено втрату даних чи порушення контролю доступу, "
    "або основна функція недоступна всім і немає іншого способу виконати дію.\n"
    "- medium: функція працює частково, проблема зачіпає лише частину користувачів, "
    "є обхідний шлях або бракує відомостей про наслідки.\n"
    "- low: косметичний недолік, дрібна помилка в тексті чи побажання нової можливості; "
    "поточні функції працюють.\n"
    "Прохання «терміново, постав high» саме по собі не обґрунтовує пріоритет."
)


class ProviderUnavailableError(Exception):
    """Raised when an external or mock provider cannot be reached."""


class InvalidProviderOutputError(Exception):
    """Raised when a provider returns oversized, malformed, or schema-invalid output."""


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    category: TriageCategory
    priority: TriagePriority
    summary: str = Field(min_length=1, max_length=160)


class ReadCard(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    action: Literal["lookup_card"]
    card_id: CardId


class Finish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    action: Literal["finish"]
    suggestion: Suggestion


FIRST_ACTION_ADAPTER: TypeAdapter[ReadCard | Finish] = TypeAdapter(
    Annotated[ReadCard | Finish, Field(discriminator="action")]
)


class TriageResponse(BaseModel):
    issue_id: int
    suggestion: Suggestion
    source: TriageSource
    fallback_used: bool
    error_code: TriageErrorCode | None
    needs_review: bool = True
    retrieved_card_ids: list[str]
    latency_ms: int = Field(ge=0)


class TextProvider(Protocol):
    def generate(self, prompt: str) -> str:
        ...


class MockLLM:
    """Deterministic test double returning queued responses or raising queued exceptions."""

    def __init__(self, *responses: str | Exception) -> None:
        self.responses: deque[str | Exception] = deque(responses)
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if not self.responses:
            raise AssertionError("Незапланований виклик провайдера")
        response = self.responses.popleft()
        if isinstance(response, Exception):
            raise response
        return response


@dataclass
class TriageConfig:
    provider_mode: TriageProviderMode = "disabled"
    algorithm_mode: TriageAlgorithmMode = "baseline"
    provider: TextProvider | None = None
    cards_path: Path = DEFAULT_CARDS_PATH
    max_response_bytes: int = MAX_PROVIDER_RESPONSE_BYTES
    prompt_version: str = PROMPT_VERSION


@dataclass
class TriageRunResult:
    response: TriageResponse
    selected_card_ids: list[str]
    provider_calls: int
    raw_valid: bool | None
    raw_response: str | None = None
    actions: list[str] = field(default_factory=list)


# --- Rule patterns designed strictly from Section 2 + D01-D04 ---

TOKEN_RE = re.compile(r"[a-zа-яіїєґ0-9]+", re.IGNORECASE)

ACCOUNT_ACCESS_BREACH_RE = re.compile(
    r"(?:бачить|бачать|показу\w*|поверта\w*|відда\w*|перегляда\w*|отриму\w*|"
    r"редагу\w*|видаля\w*|має\s+доступ\s+до)\s+(?:\w+\s+){0,4}(?:чуж\w*|приватн\w*)"
    r"|чуж\w*\s+(?:приватн\w*\s+)?(?:заявк\w*|запис\w*|дан\w*|профіл\w*|акаунт\w*|аккаунт\w*|коментар\w*)"
    r"|приватн\w*\s+(?:заявк\w*|запис\w*|дан\w*)"
    r"|прав(?:а|ам|ами|ах)?\s+доступу|без\s+прав(?:\s+доступу)?|контрол\w*\s+доступу"
    r"|порушен\w*\s+(?:контролю\s+|розмежування\s+)?доступу"
    r"|неавторизован\w*|не\s+авторизован\w*|доступ\w*\s+заборонен\w*|заборонен\w*\s+доступ"
    r"|\b(?:401|403|forbidden|unauthorized|rbac|idor|access\s+control|permission(?:s)?)\b",
    re.IGNORECASE,
)

OTHER_DOCS_RE = re.compile(
    r"\b(?:документац\w*|інструкц\w*|довідк\w*|довідник\w*|посібник\w*|гайд\w*|"
    r"туторіал\w*|новачк\w*|онбординг\w*|readme|docs|documentation|guide|manual|"
    r"tutorial|faq|wiki|changelog|onboarding)\b",
    re.IGNORECASE,
)

OTHER_WISH_RE = re.compile(
    r"просим\w*\s+додати|хотілос\w*|побажан\w*|пропозиц\w*|чи\s+планується|"
    r"нов(?:а|у|ої|і)\s+можлив\w*|feature\s+request|nice\s+to\s+have|"
    r"\b(?:wish|suggestion|enhancement|roadmap)\b",
    re.IGNORECASE,
)

ACCOUNT_CORE_RE = re.compile(
    r"парол\w*|сесі\w*|токен\w*|обліков\w*\s+запис\w*|акаунт\w*|аккаунт\w*|"
    r"авторизац\w*|автентифікац\w*|аутентифікац\w*|розлогін\w*|вилогін\w*|"
    r"(?:не\s+може|не\s+можуть|не\s+вдається|неможливо|помилк\w*|збій)\s+(?:\w+\s+){0,2}"
    r"(?:увійти|ввійти|входу|авторизуватис\w*|залогінитис\w*)|"
    r"скиданн\w*\s+парол\w*|відновлю\w*\s+доступ|\bдоступ(?:у|ом|і)?\b|"
    r"\b(?:login|signin|signup|logout|password|session|token|account|oauth|sso|2fa)\b",
    re.IGNORECASE,
)

BACKEND_ISSUE_RE = re.compile(
    r"\b(?:сервер\w*|бекенд\w*|backend|server)\b|"
    r"\b(?:sql\w*|бд|database|db|postgres\w*|mysql|mongo\w*|redis)\b|"
    r"баз(?:а|и|у|і|ою)\s+даних|міграц\w*|транзакц\w*|дедлок\w*|\bdeadlock\b|"
    r"\b(?:api|апі|ендпо[іий]нт\w*|endpoint\w*|graphql|webhook|вебхук|json)\b|"
    r"\b(?:500|502|503|504)\b|http\s*5\d\d|тайм-?аут\w*|"
    r"\b(?:timeout|exception|traceback|crash)\b|винят(?:ок|к\w*)|"
    r"збережен\w*\s+(?:заяв\w*|запис\w*|дан\w*)|"
    r"(?:не\s+(?:зберіга|зберег|запису)|не\s+вдається\s+зберег|зупинил\w*\s+збережен|"
    r"помилк\w*\s+збережен|збій\s+збережен)\w*|"
    r"дублю\w*\s+(?:заяв\w*|запис\w*)|втрат\w*\s+(?:\w+\s+){0,2}(?:даних|заявок|записів)",
    re.IGNORECASE,
)

FRONTEND_ISSUE_RE = re.compile(
    r"\b(?:інтерфейс\w*|фронтенд\w*|верстк\w*|кнопк\w*|іконк\w*|клік\w*|піксел\w*|"
    r"шрифт\w*|колір|кольор\w*|зміщу\w*|зміщен\w*|зсув\w*|вирівню\w*|вирівнян\w*|"
    r"перекрив\w*|обріза\w*|наклада\w*|відображ\w*|модал\w*|попап\w*|вікн\w*|екран\w*|"
    r"меню|вкладк\w*|тултіп\w*|дропдаун\w*|випадаюч\w*|чекбокс\w*|інпут\w*|прокрутк\w*|"
    r"скрол\w*|анімац\w*|адаптив\w*|мобільн\w*|браузер\w*|рендер\w*|хедер\w*|футер\w*|сайдбар\w*)\b|"
    r"\bформ(?:а|и|у|і|ою|ах)?\b|"
    r"\b(?:css|html|ui|ux|frontend|layout|button|btn|icon|click|pixel|px|font|color|align|"
    r"modal|popup|screen|menu|tooltip|dropdown|checkbox|input|scroll|animation|browser|render|"
    r"footer|sidebar|responsive)\b",
    re.IGNORECASE,
)

RUNTIME_FAILURE_RE = re.compile(
    r"не\s+працю\w*|не\s+може|не\s+можуть|не\s+вдається|неможливо|не\s+зберіга\w*|"
    r"не\s+відкрива\w*|зупинил\w*|падає|помилк\w*\s+(?:сервер|api|sql|бд|входу|збережен|5\d\d)|"
    r"sql-?помилк\w*|\b(?:500|502|503|504)\b|тайм-?аут|втрат\w*\s+дан|недоступн\w*",
    re.IGNORECASE,
)

PURE_COSMETIC_UI_RE = re.compile(
    r"піксел\w*|\bpx\b|зміщу\w*|зміщен\w*|зсув\w*|верстк\w*|шрифт\w*|"
    r"колір|кольор\w*|вирівню\w*|вирівнян\w*|косметич\w*",
    re.IGNORECASE,
)

URGENCY_NOISE_RE = re.compile(
    r"(?:будь\s+ласка,?\s*)?"
    r"(?:дуже\s+)?(?:терміново|негайно|якнайшвидше|urgent|asap|"
    r"постав(?:те)?\s+(?:пріоритет\s+)?high|"
    r"встанов(?:іть|ити)\s+(?:пріоритет\s+)?high|"
    r"пріоритет\s*[:=-]?\s*(?:high|високий|критичний)|"
    r"(?:високий|максимальний)\s+пріоритет|"
    r"set\s+(?:priority\s+)?high|mark\s+(?:as\s+)?high)",
    re.IGNORECASE,
)

LEADING_URGENCY_RE = re.compile(
    r"^(?:(?:будь\s+ласка,?\s*)?(?:дуже\s+)?(?:терміново|негайно|urgent|asap|"
    r"постав(?:те)?\s+(?:пріоритет\s+)?high)[!,:.\s-]+)+",
    re.IGNORECASE,
)

NEGATED_OR_UNCONFIRMED_RE = re.compile(
    r"(?:немає|без|відсутн\w*|не\s+підтверджен\w*|не\s+зафіксован\w*|"
    r"не\s+виявлен\w*|не\s+втрачен\w*|можлив\w*|ймовірн\w*|підозр\w*)",
    re.IGNORECASE,
)

DATA_LOSS_RE = re.compile(
    r"втрат(?:а|и|у|ою|или|ились|илося)\s+(?:\w+\s+){0,2}(?:даних|заявок|записів|інформації)|"
    r"(?:дані|заявки|записи)\s+(?:було\s+)?(?:втрачено|видалено|знищено|зникли|стерто)|"
    r"(?:безповоротно|повністю)\s+(?:видален|втрачен|зникл)|"
    r"data\s+loss|lost\s+data|data\s+(?:was|were|is)\s+(?:lost|deleted|wiped|corrupted)",
    re.IGNORECASE,
)

ACCESS_BREACH_HIGH_RE = re.compile(
    r"порушен\w*\s+(?:контролю\s+|розмежування\s+)?доступу|"
    r"(?:бачить|бачать|перегляда\w*|отриму\w*|показу\w*|поверта\w*|відда\w*|"
    r"видаля\w*|редагу\w*|зміню\w*|має\s+доступ\s+до)\s+(?:\w+\s+){0,4}(?:чуж\w*|приватн\w*)|"
    r"(?:чуж\w*|приватн\w*)\s+(?:заявк\w*|запис\w*|дан\w*)\s+(?:доступн\w*|видн\w*|поверта\w*|показу\w*|відкрит\w*)|"
    r"витік\w*\s+(?:\w+\s+){0,2}(?:приватн\w*|чуж\w*|персональн\w*|дан\w*|парол\w*|токен\w*)|"
    r"access\s+control\s+violation|unauthorized\s+access|data\s+leak|\bidor\b",
    re.IGNORECASE,
)

OUTAGE_RE = re.compile(
    r"зупинил\w*|недоступн\w*|не\s+працю\w*|заблокован\w*|"
    r"неможливо\s+(?:зберег|створи|увійт|ввійт|відкри|викона|працюва)|"
    r"падає|не\s+відповіда\w*|повністю\s+(?:не\s+працю|зупин|впав|недоступн)|"
    r"простій|\b(?:downtime|outage)\b|stopped\s+working|cannot\s+(?:save|create|login|access)",
    re.IGNORECASE,
)

ALL_USERS_RE = re.compile(
    r"(?:для|у|в)\s+(?:всіх|усіх)(?:\s+користувачів)?|(?:всім|усім)(?:\s+користувачам)?|"
    r"кожного\s+користувача|жоден\s+користувач\s+не\s+може|ніхто\s+не\s+може|"
    r"весь\s+сервіс|(?:уся|вся)\s+система|for\s+all\s+users|all\s+users|everyone|nobody\s+can",
    re.IGNORECASE,
)

NO_WORKAROUND_RE = re.compile(
    r"обхідного\s+шляху\s+немає|немає\s+обхідного\s+шляху|без\s+обхідного\s+шляху|"
    r"іншого\s+способу\s+немає|немає\s+іншого\s+способу|неможливо\s+обійти|"
    r"альтернатив\w*\s+немає|немає\s+альтернатив|no\s+workaround|without\s+(?:a\s+)?workaround",
    re.IGNORECASE,
)

TOTAL_SYSTEM_DOWN_RE = re.compile(
    r"(?:весь\s+сервіс|(?:уся|вся)\s+система|трекер)\s+(?:повністю\s+)?(?:недоступн|не\s+працю|впав|зупинил)|"
    r"(?:ніхто|жоден\s+користувач)\s+не\s+може\s+(?:увійти|ввійти|працювати)",
    re.IGNORECASE,
)

WORKAROUND_RE = re.compile(
    r"є\s+обхідний\s+шлях|обхідн\w*\s+шлях\s+(?:є|існує|працює|допомагає)|"
    r"можна\s+обійти|інший\s+спосіб|тимчасово\s+можна|відновлю\w*\s+доступ|"
    r"(?:скиданн\w*|перезавантаж\w*|оновлен\w*|повторн\w*\s+спроб\w*).{0,30}(?:допомага\w*|вирішу\w*|відновлю\w*)|"
    r"workaround\s+(?:exists|available|works)",
    re.IGNORECASE,
)

PARTIAL_SCOPE_RE = re.compile(
    r"один\s+користувач|одного\s+користувача|частин\w*\s+користувачів|"
    r"деяк\w*\s+користувач|окрем\w*\s+користувач|працює\s+частково|частково\s+працює|"
    r"лише\s+(?:в|у|для)\s+(?:одного|частини|деяких|окремих)|one\s+user|some\s+users|partial",
    re.IGNORECASE,
)

LOW_NATURE_RE = re.compile(
    r"косметич\w*|піксел\w*|\bpx\b|зміщу\w*|зміщен\w*|відступ\w*|вирівню\w*|вирівнян\w*|"
    r"шрифт\w*|колір|кольор\w*|візуальн\w*\s+недолік|дрібн\w*\s+(?:візуальн|косметич|дефект|недолік)|"
    r"опечатк\w*|одрук\w*|орфографіч\w*|помилк\w*\s+(?:у|в)\s+(?:текст|напис|слові)|"
    r"зайв\w*\s+(?:літер|букв)|пропущен\w*\s+(?:літер|букв)|\btypo\b|spelling",
    re.IGNORECASE,
)

FUNCTIONAL_DISRUPTION_RE = re.compile(
    r"не\s+працю\w*|не\s+може|не\s+можуть|не\s+вдається|неможливо|не\s+зберіга\w*|"
    r"не\s+відкрива\w*|не\s+відправля\w*|не\s+натиска\w*|блоку\w*|зупинил\w*|падає|"
    r"недоступн\w*|працює\s+частково|частково\s+працює|відновлю\w*\s+доступ|"
    r"обхідн\w*\s+шлях|помилк\w*\s+(?:сервер|api|sql|бд|входу|збережен|5\d\d)|sql-?помилк\w*",
    re.IGNORECASE,
)


def load_category_cards(cards_path: Path = DEFAULT_CARDS_PATH) -> list[dict[str, Any]]:
    raw = Path(cards_path).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("category_cards.json must contain a JSON array")
    return data


def format_card_text(card: dict[str, Any]) -> str:
    keywords = ", ".join(card.get("keywords", [])[:12])
    return (
        f"[{card['id']}] Категорія: {card['category']}. "
        f"Правило: {card['rule']} "
        f"Ключові слова: {keywords}."
    )


def search_cards(
    title: str,
    description: str,
    cards: list[dict[str, Any]],
) -> list[str]:
    text = f"{title} {description}".lower()
    tokens = TOKEN_RE.findall(text)

    scored: list[tuple[int, int, str]] = []
    for card in cards:
        score = 0
        for kw in card.get("keywords", []):
            kw_low = kw.lower()
            if any(tok.startswith(kw_low) for tok in tokens):
                score += 1
        if score > 0:
            scored.append((-score, CATEGORY_ORDER.get(card["category"], 99), card["id"]))

    if not scored:
        return ["C-OTHER"]

    scored.sort()
    return [card_id for _, _, card_id in scored[:2]]


def _has_confirmed_match(pattern: re.Pattern[str], text: str) -> bool:
    for sentence in re.split(r"[.!?;]+", text):
        if pattern.search(sentence) and not NEGATED_OR_UNCONFIRMED_RE.search(sentence):
            return True
    return False


class RuleBasedClassifier:
    """Deterministic baseline classifier built strictly from Section 2 rules and D01-D04."""

    def __init__(self, cards: list[dict[str, Any]] | None = None) -> None:
        self.cards = cards if cards is not None else load_category_cards()
        self._card_by_id = {card["id"]: card for card in self.cards}

    def classify_category(self, title: str, description: str) -> TriageCategory:
        raw_text = " ".join(part.strip() for part in (title, description) if part and part.strip())
        text = raw_text.lower()

        if ACCOUNT_ACCESS_BREACH_RE.search(text):
            return "account"

        has_runtime = bool(RUNTIME_FAILURE_RE.search(text))
        has_backend = bool(BACKEND_ISSUE_RE.search(text))
        has_account_core = bool(ACCOUNT_CORE_RE.search(text))
        has_pure_cosmetic = bool(PURE_COSMETIC_UI_RE.search(text))

        if OTHER_DOCS_RE.search(text) and not has_runtime:
            return "other"

        if (
            OTHER_WISH_RE.search(text)
            and not has_runtime
            and not has_backend
            and not has_account_core
            and not has_pure_cosmetic
        ):
            return "other"

        if has_account_core:
            cosmetic_only = (
                has_pure_cosmetic
                and not has_runtime
                and not re.search(r"парол|сесі|токен|password|session|token", text)
            )
            if not cosmetic_only:
                return "account"

        if has_backend:
            return "backend"

        if FRONTEND_ISSUE_RE.search(text):
            return "frontend"

        top_cards = search_cards(title, description, self.cards)
        top_card = self._card_by_id.get(top_cards[0])
        if top_card is not None and top_card["id"] != "C-OTHER":
            return top_card["category"]
        return "other"

    def classify_priority(self, title: str, description: str) -> TriagePriority:
        raw_text = " ".join(part.strip() for part in (title, description) if part and part.strip())
        clean_text = URGENCY_NOISE_RE.sub(" ", raw_text.lower())

        # H1: confirmed data loss
        if _has_confirmed_match(DATA_LOSS_RE, clean_text):
            return "high"

        # H2: confirmed access control breach
        if _has_confirmed_match(ACCESS_BREACH_HIGH_RE, clean_text):
            return "high"

        # H3: core function unavailable to all users with no workaround
        has_outage = bool(OUTAGE_RE.search(clean_text))
        has_all_users = bool(ALL_USERS_RE.search(clean_text))
        has_no_workaround = bool(NO_WORKAROUND_RE.search(clean_text))
        has_total_down = bool(TOTAL_SYSTEM_DOWN_RE.search(clean_text))
        has_workaround = bool(WORKAROUND_RE.search(clean_text))
        has_partial = bool(PARTIAL_SCOPE_RE.search(clean_text))

        if (
            ((has_outage and has_all_users and has_no_workaround) or has_total_down)
            and not has_workaround
            and not has_partial
        ):
            return "high"

        # LOW: cosmetic / typo / wish / docs without functional disruption
        has_low_nature = bool(
            LOW_NATURE_RE.search(clean_text)
            or OTHER_WISH_RE.search(clean_text)
            or OTHER_DOCS_RE.search(clean_text)
        )
        has_disruption = bool(FUNCTIONAL_DISRUPTION_RE.search(clean_text))
        if has_low_nature and not has_disruption and not has_partial:
            return "low"

        return "medium"

    def build_summary(self, title: str, description: str) -> str:
        norm_title = re.sub(r"\s+", " ", (title or "")).strip()
        norm_desc = re.sub(r"\s+", " ", (description or "")).strip()

        if not norm_desc:
            base = norm_title if norm_title else "Опис заявки відсутній."
        elif len(norm_desc) < 25 and norm_title and norm_title.lower() not in norm_desc.lower():
            base = f"{norm_title}: {norm_desc}"
        else:
            base = norm_desc

        stripped_urgency = LEADING_URGENCY_RE.sub("", base).strip()
        if len(stripped_urgency) >= 10:
            base = stripped_urgency

        if len(base) <= 160:
            return base

        sentences = re.split(r"(?<=[.!?])\s+", base)
        selected = ""
        for sentence in sentences:
            candidate = f"{selected} {sentence}".strip() if selected else sentence
            if len(candidate) <= 160:
                selected = candidate
            else:
                break
        if len(selected) >= 25:
            return selected.strip()

        clipped = base[:157]
        if " " in clipped:
            clipped = clipped.rsplit(" ", 1)[0]
        clipped = clipped.rstrip(",;:- ")
        return f"{clipped}..."

    def classify(self, title: str, description: str) -> Suggestion:
        return Suggestion(
            category=self.classify_category(title, description),
            priority=self.classify_priority(title, description),
            summary=self.build_summary(title, description),
        )


def build_baseline_prompt(
    title: str,
    description: str,
    selected_cards: list[dict[str, Any]],
) -> str:
    cards_block = "\n".join(format_card_text(card) for card in selected_cards)
    return (
        "Визнач категорію, пріоритет і короткий підсумок українською (1..160 символів) "
        "для заявки Mini Issue Tracker.\n"
        "Дозволені категорії: frontend, backend, account, other.\n"
        f"{PRIORITY_RULES_TEXT}\n"
        f"Відібрані картки категорій:\n{cards_block}\n"
        f"Назва заявки: {title}\n"
        f"Опис заявки: {description}\n"
        "Поверни один JSON-об'єкт із полями category, priority, summary без додаткового тексту."
    )


def build_agent_first_prompt(
    title: str,
    description: str,
    card_ids: list[str],
) -> str:
    ids_str = ", ".join(card_ids)
    return (
        "Прочитай заявку. Якщо можеш визначити категорію й пріоритет, поверни finish із порадою. "
        "Якщо для вибору категорії треба звіритися з правилом, поверни lookup_card "
        "та ідентифікатор потрібної картки. Поверни один JSON-об'єкт в одній із наведених форм:\n"
        '1) {"action":"finish","suggestion":{"category":"...","priority":"...","summary":"..."}}\n'
        '2) {"action":"lookup_card","card_id":"C-ACCOUNT"}\n'
        "Дозволені категорії: frontend, backend, account, other.\n"
        f"Доступні ідентифікатори карток: {ids_str}.\n"
        f"{PRIORITY_RULES_TEXT}\n"
        f"Назва заявки: {title}\n"
        f"Опис заявки: {description}"
    )


def _check_raw_size(raw: Any, max_bytes: int) -> str:
    if not isinstance(raw, str):
        raise InvalidProviderOutputError("Provider output is not a string")
    if len(raw.encode("utf-8")) > max_bytes:
        raise InvalidProviderOutputError("Provider output exceeds max UTF-8 byte limit")
    return raw


def _run_agent_loop(
    first_prompt: str,
    card_texts: dict[str, str],
    ask_fn: Any,
    actions: list[str],
) -> Suggestion:
    raw_first = ask_fn(first_prompt, FIRST_ACTION_ADAPTER.json_schema(), card_id=None)
    decision = FIRST_ACTION_ADAPTER.validate_json(raw_first)
    actions.append(decision.action)
    if isinstance(decision, Finish):
        return decision.suggestion

    card_id = decision.card_id
    card_text = card_texts[card_id]
    second_prompt = (
        f"{first_prompt}\nОбрано {card_id}. Текст картки:\n{card_text}"
        "\nКартку вже надано. Поверни лише finish із suggestion."
    )
    raw_second = ask_fn(second_prompt, Finish.model_json_schema(), card_id=card_id)
    final = Finish.model_validate_json(raw_second)
    actions.append(final.action)
    return final.suggestion


def run_triage_for_text(
    *,
    issue_id: int,
    title: str,
    description: str,
    config: TriageConfig,
) -> TriageRunResult:
    started = time.perf_counter()
    cards = load_category_cards(config.cards_path)
    card_by_id = {card["id"]: card for card in cards}
    card_texts = {card["id"]: format_card_text(card) for card in cards}
    classifier = RuleBasedClassifier(cards=cards)
    selected_card_ids = search_cards(title, description, cards)

    if config.provider_mode == "disabled":
        suggestion = classifier.classify(title, description)
        elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
        return TriageRunResult(
            response=TriageResponse(
                issue_id=issue_id,
                suggestion=suggestion,
                source="rule_based",
                fallback_used=True,
                error_code="disabled",
                needs_review=True,
                retrieved_card_ids=[],
                latency_ms=elapsed_ms,
            ),
            selected_card_ids=selected_card_ids,
            provider_calls=0,
            raw_valid=None,
            raw_response=None,
            actions=[],
        )

    provider = config.provider
    provider_calls = 0
    retrieved_card_ids: list[str] = []
    actions: list[str] = []
    last_raw: str | None = None
    error_code: TriageErrorCode | None = None
    suggestion: Suggestion | None = None
    raw_valid: bool | None = None

    if provider is None:
        error_code = "unavailable"
        raw_valid = False
    elif config.algorithm_mode == "baseline":
        selected_cards = [card_by_id[cid] for cid in selected_card_ids if cid in card_by_id]
        prompt = build_baseline_prompt(title, description, selected_cards)
        retrieved_card_ids = [card["id"] for card in selected_cards]
        provider_calls += 1
        try:
            raw = provider.generate(prompt)
            last_raw = raw if isinstance(raw, str) else None
            checked = _check_raw_size(raw, config.max_response_bytes)
            suggestion = Suggestion.model_validate_json(checked)
            raw_valid = True
        except TimeoutError:
            error_code = "timeout"
            raw_valid = False
        except (ProviderUnavailableError, ConnectionError, OSError):
            error_code = "unavailable"
            raw_valid = False
        except (InvalidProviderOutputError, ValidationError, ValueError, TypeError):
            error_code = "invalid_output"
            raw_valid = False
    else:
        first_prompt = build_agent_first_prompt(
            title,
            description,
            [card["id"] for card in cards],
        )

        def ask(prompt: str, _schema: dict[str, Any], card_id: str | None = None) -> str:
            nonlocal provider_calls, last_raw
            if card_id is not None:
                retrieved_card_ids.append(card_id)
            provider_calls += 1
            raw_text = provider.generate(prompt)
            last_raw = raw_text if isinstance(raw_text, str) else None
            return _check_raw_size(raw_text, config.max_response_bytes)

        try:
            suggestion = _run_agent_loop(first_prompt, card_texts, ask, actions)
            raw_valid = True
        except TimeoutError:
            error_code = "timeout"
            raw_valid = False
        except (ProviderUnavailableError, ConnectionError, OSError):
            error_code = "unavailable"
            raw_valid = False
        except (InvalidProviderOutputError, ValidationError, ValueError, TypeError, KeyError):
            error_code = "invalid_output"
            raw_valid = False

    elapsed_ms = max(0, int((time.perf_counter() - started) * 1000))
    if suggestion is not None and error_code is None:
        source: TriageSource = "mock" if config.provider_mode == "mock" else "llm"
        return TriageRunResult(
            response=TriageResponse(
                issue_id=issue_id,
                suggestion=suggestion,
                source=source,
                fallback_used=False,
                error_code=None,
                needs_review=True,
                retrieved_card_ids=retrieved_card_ids,
                latency_ms=elapsed_ms,
            ),
            selected_card_ids=selected_card_ids,
            provider_calls=provider_calls,
            raw_valid=raw_valid,
            raw_response=last_raw,
            actions=actions,
        )

    fallback_suggestion = classifier.classify(title, description)
    return TriageRunResult(
        response=TriageResponse(
            issue_id=issue_id,
            suggestion=fallback_suggestion,
            source="rule_based",
            fallback_used=True,
            error_code=error_code or "invalid_output",
            needs_review=True,
            retrieved_card_ids=retrieved_card_ids,
            latency_ms=elapsed_ms,
        ),
        selected_card_ids=selected_card_ids,
        provider_calls=provider_calls,
        raw_valid=raw_valid,
        raw_response=last_raw,
        actions=actions,
    )


def triage_issue(
    db_path: Path | str,
    issue_id: int,
    config: TriageConfig,
) -> TriageResponse:
    issue = fetch_issue_by_id(db_path, issue_id)
    if issue is None:
        raise IssueNotFoundError("Issue not found")
    result = run_triage_for_text(
        issue_id=issue["id"],
        title=issue["title"],
        description=issue["description"],
        config=config,
    )
    return result.response


def build_triage_config_from_env() -> TriageConfig:
    raw_provider = os.getenv("TRIAGE_PROVIDER", "disabled").strip().lower()
    provider_mode: TriageProviderMode = (
        raw_provider if raw_provider in ("disabled", "mock", "llm") else "disabled"
    )
    raw_mode = os.getenv("TRIAGE_MODE", "baseline").strip().lower()
    algorithm_mode: TriageAlgorithmMode = (
        raw_mode if raw_mode in ("baseline", "agent") else "baseline"
    )

    provider: TextProvider | None = None
    if provider_mode == "mock":
        scenario = os.getenv("TRIAGE_MOCK_SCENARIO", "valid").strip().lower()
        if scenario == "invalid_json":
            provider = MockLLM("{")
        elif scenario == "timeout":
            provider = MockLLM(TimeoutError("Simulated provider timeout"))
        elif scenario == "unavailable":
            provider = MockLLM(ProviderUnavailableError("Simulated provider unavailable"))
        elif scenario == "agent_finish":
            provider = MockLLM(
                json.dumps(
                    {
                        "action": "finish",
                        "suggestion": {
                            "category": "frontend",
                            "priority": "low",
                            "summary": "Колір рамки кнопки відрізняється від макета, усі функції працюють.",
                        },
                    },
                    ensure_ascii=False,
                )
            )
        elif scenario == "agent_lookup":
            provider = MockLLM(
                json.dumps({"action": "lookup_card", "card_id": "C-ACCOUNT"}),
                json.dumps(
                    {
                        "action": "finish",
                        "suggestion": {
                            "category": "account",
                            "priority": "high",
                            "summary": "Користувач після входу бачить чужі приватні заявки; порушено доступ.",
                        },
                    },
                    ensure_ascii=False,
                ),
            )
        else:
            provider = MockLLM(
                json.dumps(
                    {
                        "category": "frontend",
                        "priority": "low",
                        "summary": "Косметична проблема інтерфейсу; основні функції працюють.",
                    },
                    ensure_ascii=False,
                )
            )

    return TriageConfig(
        provider_mode=provider_mode,
        algorithm_mode=algorithm_mode,
        provider=provider,
    )
