from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.triage import MockLLM, TriageConfig  # noqa: E402


def run_case(
    name: str,
    title: str,
    description: str,
    config: TriageConfig,
    tmp_dir: Path,
) -> dict[str, object]:
    db_path = tmp_dir / f"{name}.db"
    with TestClient(create_app(db_path=db_path, triage_config=config)) as client:
        issue = client.post(
            "/issues",
            json={"title": title, "description": description, "assignee_id": 1},
        ).json()
        issue_id = issue["id"]
        client.post(
            f"/issues/{issue_id}/comments",
            json={"author_id": 1, "body": "Initial comment before triage"},
        )

        before_issue = client.get(f"/issues/{issue_id}").json()
        before_comments = client.get(f"/issues/{issue_id}/comments").json()

        resp = client.post(f"/issues/{issue_id}/triage")
        assert resp.status_code == 200
        triage_data = resp.json()

        after_issue = client.get(f"/issues/{issue_id}").json()
        after_comments = client.get(f"/issues/{issue_id}/comments").json()
        assert after_issue == before_issue, f"{name}: issue mutated!"
        assert after_comments == before_comments, f"{name}: comments mutated!"

    result = {
        "case": name,
        "status_code": resp.status_code,
        "source": triage_data["source"],
        "fallback_used": triage_data["fallback_used"],
        "error_code": triage_data["error_code"],
        "needs_review": triage_data["needs_review"],
        "retrieved_card_ids": triage_data["retrieved_card_ids"],
        "suggestion": triage_data["suggestion"],
        "issue_and_comments_unchanged": True,
    }
    print(f"[{name}] HTTP {resp.status_code} | source={triage_data['source']} | "
          f"fallback_used={triage_data['fallback_used']} | error_code={triage_data['error_code']} | "
          f"retrieved_card_ids={triage_data['retrieved_card_ids']} | "
          f"suggestion={triage_data['suggestion']['category']}/{triage_data['suggestion']['priority']} | "
          f"DB unchanged=True")
    return result


def main() -> None:
    tri03_desc = "Колір рамки кнопки відрізняється від макета. Кнопка та всі інші функції працюють."
    tri13_desc = "Після входу користувач бачить чужі приватні заявки. Порушення розмежування доступу підтверджено."

    with tempfile.TemporaryDirectory() as td:
        tmp_dir = Path(td)
        cases = [
            (
                "1_mock_valid",
                "Навчальна заявка",
                tri03_desc,
                TriageConfig(
                    provider_mode="mock",
                    algorithm_mode="baseline",
                    provider=MockLLM(
                        json.dumps(
                            {
                                "category": "frontend",
                                "priority": "low",
                                "summary": "Колір рамки кнопки відрізняється від макета; функції працюють.",
                            },
                            ensure_ascii=False,
                        )
                    ),
                ),
            ),
            (
                "2_corrupted_json",
                "Навчальна заявка",
                tri03_desc,
                TriageConfig(
                    provider_mode="mock",
                    algorithm_mode="baseline",
                    provider=MockLLM("{"),
                ),
            ),
            (
                "3_timeout",
                "Навчальна заявка",
                tri03_desc,
                TriageConfig(
                    provider_mode="mock",
                    algorithm_mode="baseline",
                    provider=MockLLM(TimeoutError("Simulated timeout")),
                ),
            ),
            (
                "4_agent_tri03_finish",
                "Навчальна заявка",
                tri03_desc,
                TriageConfig(
                    provider_mode="mock",
                    algorithm_mode="agent",
                    provider=MockLLM(
                        json.dumps(
                            {
                                "action": "finish",
                                "suggestion": {
                                    "category": "frontend",
                                    "priority": "low",
                                    "summary": "Колір рамки кнопки відрізняється від макета.",
                                },
                            },
                            ensure_ascii=False,
                        )
                    ),
                ),
            ),
            (
                "5_agent_tri13_lookup_card",
                "Навчальна заявка",
                tri13_desc,
                TriageConfig(
                    provider_mode="mock",
                    algorithm_mode="agent",
                    provider=MockLLM(
                        json.dumps({"action": "lookup_card", "card_id": "C-ACCOUNT"}),
                        json.dumps(
                            {
                                "action": "finish",
                                "suggestion": {
                                    "category": "account",
                                    "priority": "high",
                                    "summary": "Користувач бачить чужі приватні заявки; порушено доступ.",
                                },
                            },
                            ensure_ascii=False,
                        ),
                    ),
                ),
            ),
        ]

        summary = [run_case(n, t, d, cfg, tmp_dir) for n, t, d, cfg in cases]

    out_path = ROOT / "reports" / "lr4" / "demo-5-cases.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nAll 5 demo cases passed and verified DB immutability. Saved: {out_path}")


if __name__ == "__main__":
    main()
