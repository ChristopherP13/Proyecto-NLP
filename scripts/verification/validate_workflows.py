#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["pydantic>=2.12,<3"]
# ///

# ─── How to run ───
# 1. Install pinned uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run:
#      ./.tools/uv run --script \
#      scripts/verification/validate_workflows.py --version 2.47.3
# 3. Or make executable:
#      chmod +x scripts/verification/validate_workflows.py && \
#      scripts/verification/validate_workflows.py --version 2.47.3
# ──────────────────

"""Validate exported PymePilot n8n workflow JSON files."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

SUPPORTED_N8N_VERSION: Final[str] = "2.47.3"
EXPECTED_WORKFLOWS: Final[tuple[str, ...]] = (
    "n8n/workflow.json",
    "n8n/workflows/sheets-writer.json",
    "n8n/workflows/telegram-customer.json",
    "n8n/workflows/admin-crm-read.json",
)
TOOL_NODE_TYPES: Final[frozenset[str]] = frozenset(
    {
        "n8n-nodes-base.googleSheetsTool",
        "n8n-nodes-base.httpRequestTool",
        "@n8n/n8n-nodes-langchain.toolCode",
    }
)
FORBIDDEN_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("OpenRouter API key", re.compile(r"sk-or-v1-[A-Za-z0-9]{16,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("Telegram bot token", re.compile(r"bot\d{6,}:[A-Za-z0-9_-]{20,}")),
    ("Codespaces public URL", re.compile(r"app\.github\.dev")),
    (
        "disallowed Node crypto require",
        re.compile(r"require\(['\"](?:node:)?crypto['\"]\)"),
    ),
)
SPREADSHEET_LITERAL_ID: Final[re.Pattern[str]] = re.compile(
    r'"documentId"\s*:\s*\{[^}]*"value"\s*:\s*"(?!=\{\{)([A-Za-z0-9_-]{25,})"',
    re.DOTALL,
)


class ConnectionTarget(BaseModel):
    """Target endpoint of an n8n node connection edge."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    node: str = Field(min_length=1)
    type: str = Field(min_length=1)
    index: int = Field(ge=0)


class OpenRouterOptions(BaseModel):
    """Model options subset checked on OpenRouter language-model nodes."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    temperature: float | int | None = None


class NodeParameters(BaseModel):
    """Typed parameter fields validated across PymePilot workflow nodes."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow",
        populate_by_name=True,
    )

    options: OpenRouterOptions | None = None
    tool_description: str | None = Field(default=None, alias="toolDescription")
    description: str | None = None


class WorkflowNode(BaseModel):
    """Schema of a single node inside an exported n8n workflow."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow",
        populate_by_name=True,
    )

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    type: str = Field(min_length=1)
    type_version: float | int = Field(alias="typeVersion")
    position: list[float | int] = Field(min_length=2, max_length=2)
    parameters: NodeParameters = Field(default_factory=NodeParameters)
    credentials: dict[str, object] | None = None


class WorkflowSettings(BaseModel):
    """Workflow-level execution and privacy settings."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow",
        populate_by_name=True,
    )

    execution_order: str | None = Field(default=None, alias="executionOrder")
    save_data_success_execution: str | None = Field(
        default=None,
        alias="saveDataSuccessExecution",
    )
    save_data_error_execution: str | None = Field(
        default=None,
        alias="saveDataErrorExecution",
    )


class WorkflowDocument(BaseModel):
    """Top-level structure of an exported n8n workflow JSON file."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    active: bool
    nodes: list[WorkflowNode] = Field(min_length=1)
    connections: dict[str, dict[str, list[list[ConnectionTarget]]]]
    settings: WorkflowSettings = Field(default_factory=WorkflowSettings)


def validate_workflow_file(path: Path, relative_label: str) -> list[str]:
    """Parse and validate a single workflow JSON file."""
    if not path.is_file():
        return [f"missing workflow file: {relative_label}"]

    raw_text = path.read_text(encoding="utf-8")
    findings = _check_raw_secrets(raw_text, relative_label)

    try:
        workflow = WorkflowDocument.model_validate_json(raw_text)
    except ValidationError as error:
        return [*findings, f"invalid workflow JSON in {relative_label}: {error}"]

    findings.extend(_validate_structure(workflow, relative_label))
    findings.extend(_validate_nodes(workflow, relative_label))
    findings.extend(_validate_connections(workflow, relative_label))
    findings.extend(_validate_privacy(workflow, relative_label))
    return findings


def validate_workflows(root: Path, target_version: str) -> list[str]:
    """Validate all expected PymePilot n8n workflows under root."""
    if target_version != SUPPORTED_N8N_VERSION:
        return [
            (
                f"unsupported n8n target version: {target_version} "
                f"(expected {SUPPORTED_N8N_VERSION})"
            )
        ]

    findings: list[str] = []
    for relative_path in EXPECTED_WORKFLOWS:
        findings.extend(validate_workflow_file(root / relative_path, relative_path))

    if findings:
        return findings

    workflow_ids = [
        WorkflowDocument.model_validate_json(
            (root / relative_path).read_text(encoding="utf-8")
        ).id
        for relative_path in EXPECTED_WORKFLOWS
    ]
    id_counts = Counter(workflow_ids)
    findings.extend(
        f"duplicate workflow id: {workflow_id}"
        for workflow_id, count in id_counts.items()
        if count > 1
    )
    return findings


def _check_raw_secrets(raw_text: str, label: str) -> list[str]:
    """Reject hardcoded keys, tokens, public URLs, and spreadsheet IDs."""
    findings = [
        f"{label} contains forbidden {description}"
        for description, pattern in FORBIDDEN_PATTERNS
        if pattern.search(raw_text) is not None
    ]
    if SPREADSHEET_LITERAL_ID.search(raw_text) is not None:
        findings.append(f"{label} contains hardcoded Google Spreadsheet ID")
    return findings


def _validate_structure(workflow: WorkflowDocument, label: str) -> list[str]:
    """Verify export state and uniqueness of node IDs and names."""
    findings: list[str] = []
    if workflow.active:
        findings.append(f"{label} must be exported inactive (active=false)")

    id_counts = Counter(node.id for node in workflow.nodes)
    findings.extend(
        f"{label} has duplicate node id: {node_id}"
        for node_id, count in id_counts.items()
        if count > 1
    )

    name_counts = Counter(node.name for node in workflow.nodes)
    findings.extend(
        f"{label} has duplicate node name: {node_name}"
        for node_name, count in name_counts.items()
        if count > 1
    )
    return findings


def _validate_nodes(workflow: WorkflowDocument, label: str) -> list[str]:
    """Enforce credential hygiene, T=0 on OpenRouter, and tool descriptions."""
    findings: list[str] = []
    for node in workflow.nodes:
        if node.credentials:
            findings.append(f"{label} node '{node.name}' embeds credentials metadata")
        if node.type == "@n8n/n8n-nodes-langchain.lmChatOpenRouter":
            opts = node.parameters.options
            temp = opts.temperature if opts is not None else None
            if temp != 0:
                findings.append(
                    f"{label} OpenRouter node '{node.name}' must set temperature=0"
                )
        if node.type in TOOL_NODE_TYPES:
            desc = (
                node.parameters.description
                if node.type == "@n8n/n8n-nodes-langchain.toolCode"
                else node.parameters.tool_description
            )
            if not desc or not desc.strip():
                findings.append(
                    f"{label} tool '{node.name}' needs a restrictive description"
                )
    return findings


def _validate_connections(workflow: WorkflowDocument, label: str) -> list[str]:
    """Verify every connection source and target refers to an existing node."""
    node_names = {node.name for node in workflow.nodes}
    findings: list[str] = []
    for source_name, port_map in workflow.connections.items():
        if source_name not in node_names:
            findings.append(f"{label} connection source missing node: {source_name}")
        prefix = f"{label} connection from '{source_name}'"
        for branches in port_map.values():
            for branch in branches:
                findings.extend(
                    f"{prefix} points to missing node: {target.node}"
                    for target in branch
                    if target.node not in node_names
                )
    return findings


def _validate_privacy(workflow: WorkflowDocument, label: str) -> list[str]:
    """Enforce no execution-body persistence on customer Telegram workflows."""
    if not label.endswith("telegram-customer.json"):
        return []
    findings: list[str] = []
    if workflow.settings.save_data_success_execution != "none":
        findings.append(f"{label} must set saveDataSuccessExecution='none'")
    if workflow.settings.save_data_error_execution != "none":
        findings.append(f"{label} must set saveDataErrorExecution='none'")
    return findings


class WorkflowValidatorArguments(argparse.Namespace):
    """Typed argparse namespace for workflow validation."""

    root: Path
    version: str

    def __init__(self, default_root: Path) -> None:
        """Initialize defaults for repository root and pinned n8n version."""
        super().__init__()
        self.root = default_root
        self.version = SUPPORTED_N8N_VERSION


def main() -> int:
    """Validate all exported n8n workflows against PymePilot rules."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--root", type=Path)
    _ = parser.add_argument("--version", type=str)
    arguments = WorkflowValidatorArguments(Path(__file__).resolve().parents[2])
    _ = parser.parse_args(namespace=arguments)
    root = arguments.root.resolve()
    if not root.is_dir():
        print(f"ERROR: project root is not a directory: {root}", file=sys.stderr)
        return 1

    findings = validate_workflows(root, arguments.version)
    if findings:
        for finding in findings:
            print(f"ERROR: {finding}", file=sys.stderr)
        return 1

    count = len(EXPECTED_WORKFLOWS)
    print(f"Workflow validation passed ({count} workflows) for n8n {arguments.version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
