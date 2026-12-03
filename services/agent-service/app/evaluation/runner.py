import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.graph.router import classify

DEFAULT_DATASET = Path(__file__).resolve().parents[2] / "evals" / "chatbot_vi.jsonl"


def load_dataset(path: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    identifiers: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        case = json.loads(line)
        if not isinstance(case, dict) or not all(
            key in case for key in ("id", "inputs", "outputs", "metadata")
        ):
            raise ValueError(f"Line {line_number}: missing dataset fields")
        if case["id"] in identifiers:
            raise ValueError(f"Line {line_number}: duplicate ID {case['id']}")
        identifiers.add(case["id"])
        cases.append(case)
    if not cases:
        raise ValueError("Dataset is empty")
    return cases


def first_message(case: dict[str, Any]) -> str | None:
    if case["inputs"].get("message"):
        return str(case["inputs"]["message"])
    for step in case["inputs"].get("steps", []):
        if step.get("message"):
            return str(step["message"])
    return None


def evaluate_routing(cases: list[dict[str, Any]]) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    evaluated = 0
    matched = 0
    for case in cases:
        message = first_message(case)
        expected = case["outputs"].get("intent") or case["outputs"].get("agent")
        if not message or not expected:
            continue
        actual = classify({"content": message})["route"]
        expected = "it_advisor" if expected == "it" else expected
        evaluated += 1
        matched += int(actual == expected)
        counts[actual] += 1
    return {
        "dataset_cases": len(cases),
        "routing_cases": evaluated,
        "routing_matches": matched,
        "routing_accuracy": matched / evaluated if evaluated else None,
        "routes": dict(counts),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and evaluate the Agent dataset")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate_routing(load_dataset(args.dataset))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
