from skill_discriminator import pt

from app.store import now
from test_platform import client


SOURCE = "https://github.com/example/diagrams/blob/" + "a" * 40 + "/skill/SKILL.md"


def test_recommendation_uses_pt_when_requested_and_preserves_source(client, monkeypatch):
    calls = []

    def recommend(task, environment, **options):
        calls.append((task, environment, options))
        return {
            "recommendations": [{
                "name": "Flowcharts",
                "source": {"canonical_url": SOURCE},
                "matches": [
                    {
                        "label": "用 Mermaid 生成流程图",
                        "evidence": {"quote": "Supports flowcharts.", "url": SOURCE + "#L7"},
                    },
                    {
                        "label": "外部来源",
                        "evidence": {"quote": "Wrong source", "url": "https://example.net"},
                    },
                ],
                "conditions_to_check": ["需要 Mermaid"],
            }],
        }

    monkeypatch.setattr(pt, "recommend", recommend)
    path = "/api/v1/skills/recommendations"
    task = "用 Mermaid 画部署流程图"
    assert client.post(path, json={"task": task}, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post(path, json={"task": task, "file_ids": ["private"]}).status_code == 422
    assert client.get("/api/v1/skills/recently-used").json() == []
    assert calls == []

    first = client.post(path, json={"task": f"  {task} "})
    assert first.status_code == 200
    item, = first.json()["recommendations"]
    assert first.json()["state"] == "ready"
    assert item["reasons"] == [{
        "label": "用 Mermaid 生成流程图", "quote": "Supports flowcharts.", "url": SOURCE + "#L7",
    }]
    assert item["conditions"] == ["需要 Mermaid"]
    assert item["reference"] == f"参考公开 Skill：[Flowcharts]({SOURCE})"
    assert client.post(path, json={"task": task}).json() == first.json()
    assert calls == [(task, {}, {"limit": 3, "search_online": True, "use_model": False})]
    assert client.get("/api/v1/skills/recently-used").json() == []


def test_recognized_credentials_never_reach_pt(client, monkeypatch):
    calls = []
    monkeypatch.setattr(pt, "recommend", lambda *args, **kwargs: calls.append(args))
    known = "synthetic-configured-credential"
    github_token = "synthetic-public-source-credential"
    monkeypatch.setenv("PAN_BIE_QI_GITHUB_TOKEN", github_token)
    assert client.put("/api/v1/settings", json={"model_api_key": known}).status_code == 200
    for secret in (
        "sk-" + "a" * 32, "gho_" + "a" * 36, known, github_token,
        '{"password":"demo-password"}',
    ):
        response = client.post("/api/v1/skills/recommendations", json={"task": f"找工作区 Skill {secret}"})
        assert response.json() == {"state": "withheld", "recommendations": []}
        assert secret not in response.text
    assert calls == []


def test_recent_skills_deduplicate_successful_local_reads_and_submitted_public_refs(client):
    store = client.app.state.store
    submitted = f"任务内容\n\n参考公开 Skill：[Flowcharts]({SOURCE})"
    for ident, task in [("run-1", submitted), ("run-2", submitted), ("run-3", "其他任务")]:
        timestamp = now()
        store.execute(
            "INSERT INTO runs(id,conversation_id,task,status,permission,max_calls,max_seconds,created,updated) "
            "VALUES (?,?,?,'completed','read',1,60,?,?)",
            (ident, "conversation", task, timestamp, timestamp),
        )
    store.event("run-3", "skills", {"skills": [{"id": "private-documents"}]})
    store.event("run-3", "tool.completed", {"skill_evidence": [
        {"id": "coding-workspace", "kind": "reference", "ok": True},
        {"id": "coding-workspace", "kind": "tool", "ok": True},
        {"id": "private-documents", "kind": "tool", "ok": True},
        {"id": "private-documents", "kind": "reference", "ok": False},
        {"id": "missing-skill", "kind": "reference", "ok": True},
    ]})

    path = "/api/v1/skills/recently-used"
    assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
    items = client.get(path).json()
    assert len(items) == 2
    by_kind = {item["kind"]: item for item in items}
    assert by_kind["local"]["id"] == "coding-workspace"
    assert by_kind["public"]["reference"] == submitted.splitlines()[-1]
