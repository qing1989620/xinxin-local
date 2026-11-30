import pytest
from skill_discriminator import pt
from skill_discriminator.pt_discovery import DEEPSEEK_WEB

from app.store import now
from test_platform import client


SOURCE = "https://github.com/example/diagrams/blob/" + "a" * 40 + "/skill/SKILL.md"


def test_recommendation_uses_pt_when_requested_and_preserves_source(client, monkeypatch):
    monkeypatch.setenv("PAN_BIE_QI_DEEPSEEK_API_KEY", "synthetic-legacy-pt-key")
    assert client.put("/api/v1/settings", json={
        "model_api_key": "fixture-web-search",
    }).status_code == 200
    calls = []

    def recommend(task, environment, **options):
        calls.append((task, environment, options))
        return {
            "recommendations": [{
                "name": "Flowcharts",
                "discovery": {"channel": DEEPSEEK_WEB},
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
                "missing": [{"id": "png", "label": "导出 PNG"}],
                "conditions_to_check": ["需要 Mermaid"],
            }],
            "pipeline": {
                "discovery": {
                    "candidates": 1,
                    "searched": [{"provider": DEEPSEEK_WEB, "state": "searched"}],
                },
                "assessment": {"counts": {"eligible": 1}},
            },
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
    assert item["conditions"] == ["来源尚未证实可导出 PNG", "需要 Mermaid"]
    assert item["discovered_via"] == DEEPSEEK_WEB
    assert item["reference"] == f"参考公开 Skill：[Flowcharts]({SOURCE})"
    assert client.post(path, json={"task": task}).json() == first.json()
    assert calls == [(task, {}, {
        "limit": 5, "search_online": True, "use_model": True,
        "deepseek_api_key": "fixture-web-search",
    })]
    assert client.put("/api/v1/settings", json={
        "model_api_key": "fixture-updated-model-key",
    }).status_code == 200
    assert client.post(path, json={"task": task}).json() == first.json()
    assert calls[-1][2]["deepseek_api_key"] == "fixture-updated-model-key"
    assert len(calls) == 2
    assert client.get("/api/v1/skills/recently-used").json() == []


def test_recommendation_returns_five_distinct_verified_sources(client, monkeypatch):
    def recommend(task, environment, **options):
        assert options["limit"] == 5
        rows = []
        for index in range(6):
            source = SOURCE.replace("/skill/", f"/skill-{index}/")
            rows.append({
                "name": f"Flowcharts {index}",
                "source": {"canonical_url": source},
                "discovery": {"channel": "skills.sh"},
                "matches": [{
                    "label": "生成流程图",
                    "evidence": {"quote": "Supports flowcharts.", "url": source + "#L7"},
                }],
                "conditions_to_check": [],
            })
        rows.insert(1, rows[0])
        return {
            "recommendations": rows,
            "pipeline": {
                "discovery": {"candidates": len(rows), "searched": []},
                "assessment": {"counts": {"eligible": len(rows)}},
            },
        }

    monkeypatch.setattr(pt, "recommend", recommend)
    response = client.post("/api/v1/skills/recommendations", json={"task": "做一张流程图"})
    assert response.status_code == 200
    result = response.json()
    assert result["state"] == "ready"
    assert len(result["recommendations"]) == 5
    assert [row["url"] for row in result["recommendations"]] == [
        SOURCE.replace("/skill/", f"/skill-{index}/") for index in range(5)
    ]
    assert all(row["reasons"][0]["url"] == row["url"] + "#L7" for row in result["recommendations"])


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


@pytest.mark.parametrize("found,counts,provider_outcome,expected,reviewed", [
    (0, {}, "unavailable", "discovery_unavailable", 0),
    (0, {}, "searched", "empty", 0),
    (2, {"source_unavailable": 1, "package_review_unavailable": 1},
     "searched", "sources_incomplete", 0),
    (2, {"source_unavailable": 1, "insufficient_task_evidence": 1},
     "searched", "empty", 1),
])
def test_search_and_source_errors_stay_distinct(
    client, monkeypatch, found, counts, provider_outcome, expected, reviewed,
):
    monkeypatch.delenv("PAN_BIE_QI_DEEPSEEK_API_KEY", raising=False)
    calls = []
    assert client.put("/api/v1/settings", json={
        "model_url": "https://example.net/chat/completions",
        "model_api_key": "synthetic-other-provider",
    }).status_code == 200

    def recommend(*args, **kwargs):
        calls.append(kwargs)
        return {
            "recommendations": [],
            "pipeline": {
                "discovery": {
                    "candidates": found,
                    "searched": [{"provider": "skills.sh", "state": provider_outcome}],
                },
                "assessment": {"counts": counts},
            },
        }

    monkeypatch.setattr(pt, "recommend", recommend)
    response = client.post("/api/v1/skills/recommendations", json={"task": "做一张流程图"})
    assert response.json() == {
        "state": expected, "recommendations": [],
        "search": {"candidates": found, "reviewed": reviewed, "deepseek": "not_configured"},
    }
    assert calls[0]["deepseek_api_key"] is None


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
