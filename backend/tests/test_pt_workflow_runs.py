import json

import httpx
import pytest

from test_platform import client, frames, wait_run


@pytest.mark.parametrize(("task", "attachment", "workflow", "checks"), [
    ("用 Mermaid 画一张流程图：检出代码 → 测试 → 发布", None, "mermaid_sequence",
     {"nodes": 3, "edges": 2}),
    ("检查附件中的 CSV 中的空值和重复行", ("metrics.csv", b"a,b\nx,\nx,\ny,3\n"), "delimited_table",
     {"rows": 3, "blank_cells": 2, "duplicate_rows": 1}),
    ("检查代码变更", ("change.diff", b"--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-before\n+after \n"),
     "unified_diff", {"files": 1, "added_lines": 1, "trailing_whitespace": 1}),
    ("生成 Mermaid 流程图：提交 → 测试 → 发布", None, "mermaid_sequence",
     {"nodes": 3, "edges": 2}),
    ("查一下这份 TSV 有没有空值和重复记录", ("metrics.tsv", b"a\tb\nx\t\nx\t\n"),
     "delimited_table", {"rows": 2, "blank_cells": 2, "duplicate_rows": 1}),
])
def test_direct_send_executes_local_workflow_with_real_checks_without_model(client, task, attachment, workflow, checks):
    files = []
    if attachment:
        loaded = client.post("/api/v1/files", files={"file": (*attachment, "text/plain")})
        assert loaded.status_code == 200
        files.append(loaded.json()["id"])
    assert not client.get("/api/v1/settings").json()["model_configured"]
    payload = {"task": task, "file_ids": files, "request_key": "pt-workflow-case"}
    submitted = client.post("/api/v1/runs", json=payload)
    assert submitted.status_code == 200, submitted.json()
    run = wait_run(client, submitted.json()["id"])
    assert run["status"] == "completed"
    events = client.get(f"/api/v1/runs/{run['id']}/activity").json()
    receipt, = [event["data"] for event in events if event["kind"] == "pt.workflow"]
    assert receipt["workflow"]["id"] == workflow
    assert receipt["state"] == "verified"
    assert receipt["model_calls"] == 0
    assert all(receipt["checks"][key] == value for key, value in checks.items())
    assert json.loads(run["usage"]) == {}
    assert client.post("/api/v1/runs", json=payload).json()["id"] == run["id"]
    assert run["files"] == []


def test_flowchart_publishes_artifact_with_workspace_permission(client):
    submitted = client.post("/api/v1/runs", json={
        "task": "用 Mermaid 画一张流程图：检出代码 → 测试 → 发布",
        "permission": "workspace",
        "request_key": "pt-flowchart-artifact",
    })
    assert submitted.status_code == 200
    run = wait_run(client, submitted.json()["id"])
    artifact, = run["files"]
    assert client.app.state.library.path(artifact["id"]).read_text(encoding="utf-8") == (
        'flowchart TD\n    S1["检出代码"]\n    S2["测试"]\n    S3["发布"]\n    S1 --> S2\n    S2 --> S3\n'
    )


def test_missing_input_asks_for_attachment_and_specialized_task_preserves_agent(client):
    missing = client.post("/api/v1/runs", json={"task": "检查这份 CSV", "request_key": "pt-needs-input"})
    assert missing.status_code == 200
    run = wait_run(client, missing.json()["id"])
    receipt, = [event["data"] for event in client.app.state.store.events(run["id"]) if event["kind"] == "pt.workflow"]
    assert receipt["state"] == "needs_input" and "CSV" in run["result"]
    assert not run["files"]
    specialized = client.post("/api/v1/runs", json={
        "task": "用 Open3D 读取两份 PLY 点云并比较配准误差", "request_key": "pt-specialized",
    })
    assert specialized.status_code == 400
    assert "DeepSeek" in specialized.json()["detail"]


def test_missing_attachment_does_not_discard_conversation_context(client):
    from app.pt_workflows import prepare_workflow

    manager = client.app.state.manager
    conversation = manager.conversation()
    manager.store.message(conversation, "user", "前一轮已经选定了要核对的资料。")
    decision, operation = prepare_workflow(
        "检查这份 CSV", [], manager, permission="read", conversation_id=conversation,
    )
    assert decision["route"] == "check_requirements"
    assert operation is None


@pytest.mark.parametrize("use_skill", [False, True])
def test_extra_requirements_and_selected_skill_reach_agent_without_local_receipt(client, use_skill):
    task = "用 Mermaid 画一张流程图：提交 → 测试 → 发布"
    source = "https://github.com/example/diagrams/blob/" + "a" * 40 + "/skill/SKILL.md"
    if use_skill:
        task += f"\n\n参考公开 Skill：[Flowcharts]({source})"
    else:
        task += "，然后导出 SVG"
    calls = []

    def provider(request):
        messages = json.loads(request.content)["messages"]
        calls.append(messages)
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"},
            content=frames(content="将按本轮的交付条件处理。").encode(),
        )

    assert client.put("/api/v1/settings", json={"model_api_key": "fixture-pt-route-model-key"}).status_code == 200
    client.app.state.manager.model_transport = httpx.MockTransport(provider)
    response = client.post("/api/v1/runs", json={"task": task, "max_calls": 1, "request_key": "pt-composite-task"})
    assert response.status_code == 200
    run = wait_run(client, response.json()["id"])
    assert run["status"] == "completed"
    messages, = calls
    assert any(task in message["content"] for message in messages if message["role"] == "user")
    activity = client.get(f"/api/v1/runs/{run['id']}/activity").json()
    assert any(event["kind"] == "pt.route" and event["data"]["route"] == "check_requirements" for event in activity)
    assert not any(event["kind"] == "pt.workflow" for event in activity)
    if use_skill:
        proof, = [event["data"]["references"][0] for event in activity if event["kind"] == "pt.references"]
        assert proof["url"] == source


def test_known_credential_blocks_send_before_storing_a_run_or_calling_provider(client):
    credential = "synthetic-Bound-Credential"
    assert client.put("/api/v1/settings", json={"model_api_key": credential}).status_code == 200
    calls = []
    client.app.state.manager.model_transport = httpx.MockTransport(
        lambda request: calls.append(request) or httpx.Response(500),
    )
    result = client.post("/api/v1/runs", json={
        "task": f"用 Mermaid 画流程图：提交 → {credential} → 发布",
        "request_key": "pt-withheld-credential",
    })
    assert result.status_code == 400
    assert "检测到凭据" in result.json()["detail"]
    assert credential not in result.text
    assert client.get("/api/v1/runs").json() == []
    assert calls == []
