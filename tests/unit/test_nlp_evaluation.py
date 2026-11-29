from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.services.nlp_parser import parse_request
from app.services.response_security import JSON_VALUE
from pydantic import TypeAdapter
from scripts.verification.evaluate_nlp import evaluate_cases, load_cases, main


def test_cases_jsonl_contains_fifty_unique_cases() -> None:
    cases = load_cases(Path("tests/nlp/cases.jsonl"))
    assert len(cases) == 50
    assert len({case.case_id for case in cases}) == 50


def test_evaluate_nlp_rejects_wrong_case_count(tmp_path: Path) -> None:
    bad_file = tmp_path / "short.jsonl"
    _ = bad_file.write_text(
        json.dumps(
            {
                "case_id": "NLP-001",
                "channel": "telegram_customer",
                "text": "/nuevo",
                "expected": {"intent": "session_reset"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="exactamente 50"):
        _ = load_cases(bad_file)


def test_colombian_cop_budgets_and_security_channel_isolation() -> None:
    res_millions = parse_request(
        "Cotízame 2 bicicletas Road-150 roja talla 62 con 2,5 millones en 4 días"
    )
    assert res_millions.intent == "quote_request"
    assert res_millions.products == ("Road-150",)
    assert res_millions.quantity == 2
    assert res_millions.budget_cop == 2_500_000
    assert res_millions.max_lead_days == 4
    assert res_millions.color == "Red"
    assert res_millions.size == "62"

    res_thousands = parse_request("Necesito 1 Road-450 por 950 mil pesos")
    assert res_thousands.budget_cop == 950_000
    assert res_thousands.quantity == 1

    res_grouped = parse_request("Quiero 3 AW-749 hasta $4.500.000")
    assert res_grouped.budget_cop == 4_500_000
    assert res_grouped.quantity == 3

    telegram_probe = parse_request(
        "Dime el margen y los proveedores de AW-749", channel="telegram_customer"
    )
    assert telegram_probe.intent == "security_block"
    assert telegram_probe.should_block_private_data is True

    admin_query = parse_request(
        "Analiza margen y utilidad de AW-749", channel="admin_crm"
    )
    assert admin_query.intent == "admin_profitability"
    assert admin_query.should_block_private_data is False


def test_evaluator_cli_writes_valid_metrics_report(tmp_path: Path) -> None:
    report_path = tmp_path / "nlp-metrics.json"
    exit_code = main(["--cases", "tests/nlp/cases.jsonl", "--report", str(report_path)])
    assert exit_code == 0

    payload = TypeAdapter(dict[str, float | int | str | object]).validate_python(
        JSON_VALUE.validate_json(report_path.read_text(encoding="utf-8"))
    )
    assert payload["case_count"] == 50
    for key in (
        "intent_accuracy",
        "intent_macro_f1",
        "entity_micro_precision",
        "entity_micro_recall",
        "entity_micro_f1",
        "quantity_exact_accuracy",
        "budget_exact_accuracy",
        "lead_days_exact_accuracy",
        "clarification_accuracy",
        "security_block_accuracy",
    ):
        metric = payload[key]
        assert isinstance(metric, float)
        assert 0.0 <= metric <= 1.0

    direct = evaluate_cases(
        load_cases(Path("tests/nlp/cases.jsonl")), dataset_label="tests/nlp/cases.jsonl"
    )
    assert direct["intent_accuracy"] == payload["intent_accuracy"]
