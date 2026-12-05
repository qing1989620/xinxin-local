"""Run the PT workflows supported by the local Xinxin file library."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class LocalWorkflowResult:
    markdown: str
    receipt: dict
    files: list[dict] = field(default_factory=list)


def prepare_workflow(task, attachments, manager, *, server_id=None, allow_memory=False):
    try:
        from skill_discriminator.pt_workflows import (
            MAX_INPUT_BYTES, MERMAID, WORKFLOWS, plan_task, run_workflow,
        )
    except ImportError:
        return None, None

    attachment = attachments[0] if len(attachments) == 1 else None
    kind = Path(attachment["name"]).suffix.lower() if attachment else None
    available = set(WORKFLOWS) if not server_id and not allow_memory else set()
    if attachments:
        available.discard(MERMAID.id)
    decision = plan_task(task, available_workflows=available, input_kind=kind)
    if decision["route"] == "standard":
        return None, None
    if decision["route"] == "check_requirements":
        return decision, None
    if decision["route"] == "local_workflow" and attachment and attachment["size"] > MAX_INPUT_BYTES:
        decision.update(route="needs_input", reason="请添加一份 1 MiB 以内的文件。")

    workflow = decision["workflow"]
    if len(attachments) > 1 and decision["route"] == "needs_input":
        decision["reason"] = "请只保留本轮要核对的一份附件。"

    def execute():
        data = b""
        if attachment:
            path = manager.library.path(attachment["id"])
            with path.open("rb") as source:
                data = source.read(MAX_INPUT_BYTES + 1)
        return run_workflow(workflow["id"], task, input_kind=kind, content=data)

    async def operation(ident, cancelled):
        receipt = {"workflow": workflow, "model_calls": 0}
        if decision["route"] == "needs_input":
            return LocalWorkflowResult(decision["reason"], {**receipt, "state": "needs_input"})
        try:
            result = await asyncio.to_thread(execute)
        except (OSError, ValueError) as error:
            message = str(error) if isinstance(error, ValueError) else "本机无法读取这份附件。"
            return LocalWorkflowResult(message, {**receipt, "state": "input_invalid"})
        if cancelled.is_set():
            raise asyncio.CancelledError()
        files = []
        if result.artifact:
            name, content = result.artifact
            source = content.decode()
            if manager.redact(source, known_forms=manager.secret_forms()) == source:
                files.append(manager.library.save(name, content, "text/plain", run_id=ident, extract=False))
        return LocalWorkflowResult(
            result.markdown, {**receipt, "state": "verified", "checks": result.checks}, files,
        )

    return decision, operation
