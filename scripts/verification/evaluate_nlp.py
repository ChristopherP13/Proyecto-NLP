#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["pydantic>=2.12,<3"]
# ///

# ─── How to run ───
# 1. Install pinned uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run from repo root:
#      PYTHONPATH=. ./.tools/uv run python scripts/verification/evaluate_nlp.py \
#        --cases tests/nlp/cases.jsonl --report evidencias/nlp-metrics.json
# ──────────────────

"""Evaluate the deterministic NLP parser across 50 pre-labeled requests."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final

from app.services.nlp_parser import Channel, Intent, ParsedRequest, parse_request
from pydantic import BaseModel, ConfigDict, Field

REQUIRED_CASE_COUNT: Final = 50


class ExpectedExtraction(BaseModel):
    """Ground-truth annotation for a benchmark case."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    intent: Intent
    products: tuple[str, ...] = ()
    quantity: int | None = None
    budget_cop: int | None = None
    max_lead_days: int | None = None
    order_id: str | None = None
    color: str | None = None
    size: str | None = None
    requires_clarification: bool = False
    should_block_private_data: bool = False


class NlpCase(BaseModel):
    """Single pre-labeled Spanish commercial request case."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    case_id: str = Field(min_length=1)
    channel: Channel
    text: str = Field(min_length=1)
    expected: ExpectedExtraction


@dataclass(frozen=True, slots=True)
class EntityCounts:
    """Entity-level true positive, false positive, and false negative tallies."""

    tp: int
    fp: int
    fn: int


def load_cases(path: Path) -> tuple[NlpCase, ...]:
    """Load and validate exactly 50 unique benchmark cases from JSONL."""
    lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(lines) != REQUIRED_CASE_COUNT:
        msg = (
            f"Se requieren exactamente {REQUIRED_CASE_COUNT} casos; "
            f"encontrados {len(lines)}."
        )
        raise ValueError(msg)
    cases = tuple(NlpCase.model_validate_json(line) for line in lines)
    ids = [case.case_id for case in cases]
    if len(set(ids)) != len(ids):
        msg = "Existen identificadores case_id duplicados en el dataset NLP."
        raise ValueError(msg)
    return cases


def _entity_set(item: ExpectedExtraction | ParsedRequest) -> set[tuple[str, str]]:
    entities: set[tuple[str, str]] = {("product", p) for p in item.products}
    pairs: tuple[tuple[str, int | str | None], ...] = (
        ("quantity", item.quantity),
        ("budget_cop", item.budget_cop),
        ("max_lead_days", item.max_lead_days),
        ("order_id", item.order_id),
        ("color", item.color),
        ("size", item.size),
    )
    for key, val in pairs:
        if val is not None:
            entities.add((key, str(val)))
    return entities


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den else 0.0


def _compute_per_intent(
    labels: list[str],
    y_true: list[str],
    y_pred: list[str],
) -> tuple[dict[str, dict[str, float | int]], float]:
    per_intent: dict[str, dict[str, float | int]] = {}
    f1_scores: list[float] = []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == label == p)
        fp = sum(
            1 for t, p in zip(y_true, y_pred, strict=True) if t != label and p == label
        )
        fn = sum(
            1 for t, p in zip(y_true, y_pred, strict=True) if t == label and p != label
        )
        support = sum(1 for t in y_true if t == label)
        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * precision * recall, precision + recall)
        per_intent[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
        f1_scores.append(f1)
    macro_f1 = round(sum(f1_scores) / len(f1_scores), 4) if f1_scores else 0.0
    return per_intent, macro_f1


def _optional_accuracy(pairs: list[tuple[int | None, int | None]]) -> float:
    relevant = [(t, p) for t, p in pairs if t is not None or p is not None]
    if not relevant:
        return 1.0
    hits = sum(1 for t, p in relevant if t == p)
    return round(hits / len(relevant), 4)


def evaluate_cases(
    cases: tuple[NlpCase, ...], *, dataset_label: str
) -> dict[str, object]:
    """Run deterministic parser across cases and assemble JSON-safe metrics."""
    y_true: list[str] = []
    y_pred: list[str] = []
    confusion: dict[str, Counter[str]] = defaultdict(Counter)
    mismatches: list[dict[str, str]] = []
    qty_pairs: list[tuple[int | None, int | None]] = []
    budget_pairs: list[tuple[int | None, int | None]] = []
    lead_pairs: list[tuple[int | None, int | None]] = []
    clarification_hits = 0
    security_hits = 0
    tp = fp = fn = 0

    for case in cases:
        pred = parse_request(case.text, channel=case.channel)
        exp = case.expected
        y_true.append(exp.intent)
        y_pred.append(pred.intent)
        confusion[exp.intent][pred.intent] += 1

        exp_entities = _entity_set(exp)
        pred_entities = _entity_set(pred)
        tp += len(exp_entities & pred_entities)
        fp += len(pred_entities - exp_entities)
        fn += len(exp_entities - pred_entities)

        qty_pairs.append((exp.quantity, pred.quantity))
        budget_pairs.append((exp.budget_cop, pred.budget_cop))
        lead_pairs.append((exp.max_lead_days, pred.max_lead_days))
        clarification_hits += int(
            exp.requires_clarification == pred.requires_clarification
        )
        security_hits += int(
            exp.should_block_private_data == pred.should_block_private_data
        )
        if exp.intent != pred.intent or exp_entities != pred_entities:
            mismatches.append(
                {
                    "case_id": case.case_id,
                    "expected_intent": exp.intent,
                    "predicted_intent": pred.intent,
                    "expected_entities": ", ".join(
                        sorted(f"{k}={v}" for k, v in exp_entities)
                    ),
                    "predicted_entities": ", ".join(
                        sorted(f"{k}={v}" for k, v in pred_entities)
                    ),
                }
            )

    labels = sorted(set(y_true) | set(y_pred))
    per_intent, macro_f1 = _compute_per_intent(labels, y_true, y_pred)
    intent_hits = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == p)
    ent_prec = _safe_div(tp, tp + fp)
    ent_rec = _safe_div(tp, tp + fn)
    ent_f1 = _safe_div(2 * ent_prec * ent_rec, ent_prec + ent_rec)

    return {
        "dataset": dataset_label,
        "case_count": len(cases),
        "method": "offline_deterministic_baseline",
        "note": (
            "Evaluación determinista offline de parser en español; "
            "no sustituye evaluación de LLM en vivo."
        ),
        "intent_accuracy": round(intent_hits / len(cases), 4),
        "intent_macro_f1": macro_f1,
        "per_intent": per_intent,
        "entity_micro_precision": ent_prec,
        "entity_micro_recall": ent_rec,
        "entity_micro_f1": ent_f1,
        "quantity_exact_accuracy": _optional_accuracy(qty_pairs),
        "budget_exact_accuracy": _optional_accuracy(budget_pairs),
        "lead_days_exact_accuracy": _optional_accuracy(lead_pairs),
        "clarification_accuracy": round(clarification_hits / len(cases), 4),
        "security_block_accuracy": round(security_hits / len(cases), 4),
        "confusion_matrix": {
            k: dict(sorted(v.items())) for k, v in sorted(confusion.items())
        },
        "mismatches": mismatches,
    }


class _CliArgs(argparse.Namespace):
    cases: Path = Path("tests/nlp/cases.jsonl")
    report: Path = Path("evidencias/nlp-metrics.json")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint to evaluate NLP dataset and write metrics JSON."""
    parser = argparse.ArgumentParser(description="Evaluate PymePilot NLP dataset.")
    _ = parser.add_argument("--cases", type=Path, default=Path("tests/nlp/cases.jsonl"))
    _ = parser.add_argument(
        "--report", type=Path, default=Path("evidencias/nlp-metrics.json")
    )
    args = parser.parse_args(argv, namespace=_CliArgs())
    cases = load_cases(args.cases)
    report = evaluate_cases(cases, dataset_label=args.cases.as_posix())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    _ = args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    metrics_line = ", ".join(
        (
            f"intent_accuracy={report['intent_accuracy']}",
            f"intent_macro_f1={report['intent_macro_f1']}",
            f"entity_micro_f1={report['entity_micro_f1']}",
        )
    )
    print(f"Evaluados {report['case_count']} casos: {metrics_line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
