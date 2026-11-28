from __future__ import annotations

import shutil
from pathlib import Path
from typing import Final

from scripts.verification.validate_workflows import (
    EXPECTED_WORKFLOWS,
    SUPPORTED_N8N_VERSION,
    ConnectionTarget,
    WorkflowDocument,
    validate_workflow_file,
    validate_workflows,
)

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]


def _copy_workflows(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for relative_path in EXPECTED_WORKFLOWS:
        destination = root / relative_path
        _ = destination.parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.copyfile(REPOSITORY_ROOT / relative_path, destination)
    return root


def test_repository_workflows_pass_validation() -> None:
    findings = validate_workflows(REPOSITORY_ROOT, SUPPORTED_N8N_VERSION)
    assert findings == []


def test_validator_requires_admin_read_workflow(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    (root / "n8n/workflows/admin-crm-read.json").unlink()

    findings = validate_workflows(root, SUPPORTED_N8N_VERSION)

    assert any(
        "missing workflow file: n8n/workflows/admin-crm-read.json" in item
        for item in findings
    )


def test_validator_rejects_embedded_credentials(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflow.json"
    doc = WorkflowDocument.model_validate_json(wf_path.read_text(encoding="utf-8"))
    doc.nodes[1].credentials = {"openRouterApi": {"id": "secret-id", "name": "Mine"}}
    _ = wf_path.write_text(doc.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflow.json")
    assert any("embeds credentials metadata" in item for item in findings)


def test_validator_rejects_nonzero_openrouter_temperature(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflow.json"
    doc = WorkflowDocument.model_validate_json(wf_path.read_text(encoding="utf-8"))
    for node in doc.nodes:
        if (
            node.type == "@n8n/n8n-nodes-langchain.lmChatOpenRouter"
            and node.parameters.options is not None
        ):
            node.parameters.options.temperature = 0.4
    _ = wf_path.write_text(doc.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflow.json")
    assert any("must set temperature=0" in item for item in findings)


def test_validator_rejects_dangling_connection(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflows/sheets-writer.json"
    doc = WorkflowDocument.model_validate_json(wf_path.read_text(encoding="utf-8"))
    doc.connections["Trigger Escritor Serializado"] = {
        "main": [[ConnectionTarget(node="Nodo Inexistente", type="main", index=0)]]
    }
    _ = wf_path.write_text(doc.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflows/sheets-writer.json")
    assert any("points to missing node: Nodo Inexistente" in item for item in findings)


def test_validator_rejects_duplicate_workflow_ids(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    first_path = root / EXPECTED_WORKFLOWS[0]
    second_path = root / EXPECTED_WORKFLOWS[1]
    first = WorkflowDocument.model_validate_json(first_path.read_text(encoding="utf-8"))
    second = WorkflowDocument.model_validate_json(
        second_path.read_text(encoding="utf-8")
    )
    second.id = first.id
    _ = second_path.write_text(second.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflows(root, SUPPORTED_N8N_VERSION)

    assert any("duplicate workflow id" in finding for finding in findings)


def test_validator_rejects_active_export(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflows/sheets-writer.json"
    doc = WorkflowDocument.model_validate_json(wf_path.read_text(encoding="utf-8"))
    doc.active = True
    _ = wf_path.write_text(doc.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflows/sheets-writer.json")
    assert any("active=false" in item for item in findings)


def test_validator_rejects_telegram_execution_persistence(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflows/telegram-customer.json"
    doc = WorkflowDocument.model_validate_json(wf_path.read_text(encoding="utf-8"))
    doc.settings.save_data_success_execution = "all"
    _ = wf_path.write_text(doc.model_dump_json(by_alias=True), encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflows/telegram-customer.json")
    assert any("saveDataSuccessExecution='none'" in item for item in findings)


def test_validator_rejects_disallowed_node_crypto_require(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    wf_path = root / "n8n/workflow.json"
    raw = wf_path.read_text(encoding="utf-8").replace(
        "const requestId = makeId('REQ');",
        "const c = require('node:crypto'); const requestId = c.randomUUID();",
    )
    _ = wf_path.write_text(raw, encoding="utf-8")

    findings = validate_workflow_file(wf_path, "n8n/workflow.json")
    assert any("disallowed Node crypto require" in item for item in findings)
