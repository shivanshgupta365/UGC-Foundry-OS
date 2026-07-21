import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Settings, get_settings
from .database import SessionLocal
from .models import CodexRun

TASK_GUIDANCE = {
    "CAMPAIGN_STRATEGY": "Build a specific campaign strategy with audience insight, angle, hypothesis, evidence needs, risks, and next actions.",
    "RESEARCH_BRIEF": "Turn the supplied context into a research brief. Separate facts, assumptions, questions, and evidence required. Never invent citations.",
    "CREATIVE_REVIEW": "Review the creative for clarity, credibility, creator-native fit, compliance risk, and conversion strength. Recommend exact edits.",
    "WINNER_VARIATIONS": "Create meaningfully different variations from the winning pattern while preserving its evidenced mechanism.",
    "WORKFLOW_IMPROVEMENT": "Improve one named UGC production stage using the supplied project state. Return precise replacement fields only for that stage, leave unrelated replacement fields empty, preserve verified facts, and expose risks and evidence needs.",
}


def _probe_codex(executable: str, enabled: bool) -> dict[str, Any]:
    """Inspect the local credential envelope without reading or exposing token values."""
    auth_mode = ""
    credentials_available = False
    auth_path = Path.home() / ".codex" / "auth.json"
    try:
        envelope = json.loads(auth_path.read_text(encoding="utf-8"))
        auth_mode = str(envelope.get("auth_mode") or "")
        tokens = envelope.get("tokens")
        has_token_bundle = isinstance(tokens, dict) and any(bool(value) for value in tokens.values())
        has_api_key = bool(envelope.get("OPENAI_API_KEY"))
        credentials_available = has_token_bundle or has_api_key
    except (OSError, json.JSONDecodeError):
        pass
    if auth_mode == "chatgpt" and credentials_available:
        detail = "Codex CLI automation credentials ready"
    elif credentials_available:
        detail = f"{auth_mode or 'API'} credentials available"
    else:
        detail = "Run `codex login` once to authorize the local automation runtime"
    return {
        "enabled": enabled,
        "installed": True,
        "authenticated": credentials_available,
        "automation_ready": enabled and credentials_available,
        "auth_mode": auth_mode or None,
        "version": "Codex CLI",
        "detail": detail,
        "executable": executable,
        "sandbox": "read-only",
        "local_models_remain_default": True,
    }


class CodexPower:
    """Opt-in intelligence through an already authenticated local Codex CLI.

    Each run is ephemeral, read-only, and rooted in an empty app-owned sandbox;
    it cannot mutate the UGC Foundry source tree or media library.
    """

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def status(self) -> dict[str, Any]:
        executable = shutil.which(self.settings.codex_cli_path)
        if not executable:
            return {
                "enabled": self.settings.codex_cli_enabled,
                "installed": False,
                "authenticated": False,
                "detail": "Codex CLI is not installed",
            }
        status = _probe_codex(
            executable,
            self.settings.codex_cli_enabled and self.settings.app_env == "development",
        )
        if self.settings.app_env != "development":
            status["detail"] = "Codex is repository development tooling, not a desktop runtime"
        return status

    def run(self, task_type: str, prompt: str, context: dict[str, Any]) -> dict[str, Any]:
        status = self.status()
        if self.settings.app_env != "development":
            raise RuntimeError("Codex is not available in the desktop production runtime")
        if not self.settings.codex_cli_enabled:
            raise RuntimeError("Codex Power Mode is disabled")
        if not status.get("installed") or not status.get("authenticated"):
            raise RuntimeError("Codex CLI must be installed and signed in before Power Mode can run")
        if task_type not in TASK_GUIDANCE:
            raise ValueError("Unsupported Codex Power task")

        run_root = self.settings.codex_sandbox_root / str(uuid.uuid4())
        run_root.mkdir(parents=True, exist_ok=False)
        output_path = run_root / "result.json"
        schema_name = "workflow-improvement.schema.json" if task_type == "WORKFLOW_IMPROVEMENT" else "power-result.schema.json"
        schema_path = self.settings.resource_root / "prompts/codex" / schema_name
        instruction = {
            "role": "You are the optional strategy and creative intelligence layer inside UGC Foundry OS.",
            "task": TASK_GUIDANCE[task_type],
            "operator_prompt": prompt,
            "context": context,
            "rules": [
                "Return only the requested structured result.",
                "Never claim that an unverified source, testimonial, permission, or result is verified.",
                "Clearly distinguish facts from assumptions.",
                "Do not modify files or run external actions.",
                "For workflow improvement, fill only the replacement fields relevant to context.stage and use empty strings or arrays for every other replacement field.",
            ],
        }
        command = [
            shutil.which(self.settings.codex_cli_path) or self.settings.codex_cli_path,
            "exec",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--cd",
            str(run_root),
            "--output-schema",
            str(schema_path),
            "--output-last-message",
            str(output_path),
            "--color",
            "never",
        ]
        if self.settings.codex_model:
            command.extend(["--model", self.settings.codex_model])
        command.append(json.dumps(instruction, ensure_ascii=True))
        started = datetime.now(timezone.utc)
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=self.settings.codex_timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or completed.stdout or "Codex task failed")[-2000:])
        try:
            result = json.loads(output_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError("Codex did not return valid structured JSON") from error
        result["provenance"] = {
            "provider": "codex-cli",
            "locality": "HYBRID",
            "billing": "ChatGPT plan or configured Codex credits",
            "sandbox": "read-only",
            "started_at": started.isoformat(),
        }
        return result


def execute_codex_run(run_id: uuid.UUID) -> None:
    """Background entrypoint that persists completion or failure for recovery/UI."""
    with SessionLocal() as db:
        run = db.get(CodexRun, run_id)
        if not run:
            return
        run.status = "RUNNING"
        run.started_at = datetime.now(timezone.utc)
        db.commit()
        try:
            context = run.command_metadata.get("context", {})
            result = CodexPower().run(run.task_type, run.prompt, context)
            run.output = result
            run.status = "COMPLETED"
        except Exception as error:
            run.error = str(error)[:4000]
            run.status = "FAILED"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
