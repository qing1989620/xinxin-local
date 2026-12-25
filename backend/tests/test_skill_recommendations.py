import hashlib
import json

import httpx
import pytest
from skill_discriminator import pt
from skill_discriminator.pt_discovery import DEEPSEEK_WEB, Candidate

from app.store import now
from test_platform import client, frames, wait_run


SOURCE = "https://github.com/example/diagrams/blob/" + "a" * 40 + "/skill/SKILL.md"


def test_composer_only_shows_skills_with_scoped_operation_and_output_evidence(client, monkeypatch):
    revision = "b" * 40
    sources = {}
    candidates = []
    for name, body in {
        "explorer": "Explore a dataset to inspect missing observations and distributions.",
        "storage": "Archive data and copy spreadsheets.",
        "numbered": "**Workflow A**\nCreate scatter plots.\nCheck the input.\n\n**Workflow B**\nSave the result as SVG.",
        "separate": "## Scatter\nCreate scatter plots. Save as PNG.\n## Bar\nExport bar charts as SVG.",
        "supported": "## Scatter\nCreate scatter plots.\nSave the result as SVG.",
    }.items():
        repo = f"example/{name}"
        url = f"https://github.com/{repo}/blob/{revision}/SKILL.md"
        raw = f"---\nname: {name}\ndescription: {('Data analysis guide.' if name == 'explorer' else 'Matplotlib chart guidance.')}\nlicense: MIT\n---\n\n{body}\n"
        candidates.append(Candidate(url, repo, name, "fixture", None))
        sources[url] = {
            "state": "imported",
            "package": {
                "identity": name, "files": {"SKILL.md": raw}, "inventory": ["SKILL.md"], "inventory_complete": True,
            },
            "source": {
                "canonical_url": url, "repository": repo, "commit": revision, "skill_path": "SKILL.md",
                "package_root": "",
                "file_hashes": {"SKILL.md": {"raw_bytes_sha256": hashlib.sha256(raw.encode()).hexdigest()}},
            },
        }

    monkeypatch.setattr(pt, "discover", lambda *_args, **_kwargs: (
        candidates, {"candidates": len(candidates), "searched": []},
    ))
    monkeypatch.setattr(pt.source_import, "import_link", lambda url, **_kwargs: sources[url])
    monkeypatch.delenv("PAN_BIE_QI_E5_DIR", raising=False)
    response = client.post("/api/v1/skills/recommendations", json={
        "task": "Create a Matplotlib scatter plot and export it as SVG.",
    })
    assert response.status_code == 200
    data = response.json()
    assert [item["name"] for item in data["recommendations"]] == ["supported"]
    [choice] = data["recommendations"]
    [proof] = choice["reasons"]
    assert proof["requirement_id"] == "matplotlib_scatter"
    assert proof["url"] == f"https://github.com/example/supported/blob/{revision}/SKILL.md#L8"
    [requirement] = data["requirements"]
    assert requirement["covered"] is True

    response = client.post("/api/v1/skills/recommendations", json={"task": "数据分析"})
    assert response.status_code == 200
    [explorer] = response.json()["recommendations"]
    assert explorer["name"] == "explorer"
    assert explorer["reasons"][0]["requirement_id"] == "data_analysis"
    assert "github.com/example/explorer/blob/" in explorer["reasons"][0]["url"]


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


def test_focused_search_keeps_original_task_and_delivers_checked_source(client, monkeypatch):
    desired = {"id": "point_cloud_error", "label": "评估点云配准误差"}
    task = "对两份 PLY 点云做配准并对比误差"
    pin = SOURCE + "#L7"
    seen = []

    def recommend(received, environment, **options):
        seen.append((received, options.get("focus")))
        return {
            "requirements": [desired],
            "recommendations": [{
                "name": "Point Cloud Example",
                "source": {"canonical_url": SOURCE},
                "discovery": {"channel": "skills.sh"},
                "matches": [{**desired, "evidence": {"quote": "Compare using RMSE.", "url": pin}}],
                "conditions_to_check": ["需要样本点云"],
            }],
            "pipeline": {"discovery": {"candidates": 1, "searched": []},
                         "assessment": {"counts": {"eligible": 1}}},
        }

    def provider(request):
        messages = json.loads(request.content)["messages"]
        system_text = "\n".join(message["content"] for message in messages if message["role"] == "system")
        assert pin in system_text and desired["label"] in system_text
        assert "Compare using RMSE." not in system_text
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=frames(content="请提供样本以核对误差。").encode())

    monkeypatch.setattr(pt, "recommend", recommend)
    client.app.state.manager.model_transport = httpx.MockTransport(provider)
    path = "/api/v1/skills/recommendations"
    result = client.post(path, json={"task": task, "focus": [desired["id"]]}).json()
    assert result["requirements"] == [{**desired, "covered": True}]
    ref = result["recommendations"][0]["reference"]
    assert seen == [(task, (desired["id"],))]
    assert client.put("/api/v1/settings", json={"model_api_key": "synthetic-fixture-model-key"}).status_code == 200
    local_ref = "本轮请用 load_skill 读取「coding-workspace」，参考其中与任务有关的方法。"
    response = client.post("/api/v1/runs", json={
        "task": "\n\n".join((task, local_ref, ref)),
        "max_calls": 1,
        "request_key": "pt-selected-source-proof",
    })
    assert response.status_code == 200
    run = wait_run(client, response.json()["id"])
    assert run["status"] == "completed", run
    events = client.get(f"/api/v1/runs/{run['id']}/activity").json()
    proof, = [item["data"]["references"][0] for item in events if item["kind"] == "pt.references"]
    assert proof["basis"] == "source_lines"
    assert proof["matches"] == [{"label": desired["label"], "url": pin}]
    assert seen == [(task, (desired["id"],))]


def test_focus_accepts_capability_id_for_a_tool_with_hyphen(client, monkeypatch):
    monkeypatch.setattr(pt, "discover", lambda *_args, **_kwargs: ([], {"candidates": 0, "searched": []}))
    quote = chr(96)
    response = client.post("/api/v1/skills/recommendations", json={
        "task": f"Use {quote}jq{quote} and use {quote}rg-cli{quote} to organize these lines",
        "focus": ["tool_rg-cli"],
    })
    assert response.status_code == 200
    assert response.json()["requirements"] == [{"id": "tool_rg-cli", "label": "使用 rg-cli", "covered": False}]


@pytest.mark.parametrize("found,counts,provider_outcome,expected,reviewed", [
    (0, {}, "unavailable", "discovery_unavailable", 0),
    (0, {}, "searched", "empty", 0),
    (2, {"source_unavailable": 1, "package_review_unavailable": 1},
     "searched", "sources_incomplete", 0),
    (2, {"source_unavailable": 1, "insufficient_task_evidence": 1},
     "searched", "sources_incomplete", 1),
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
