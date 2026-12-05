"""Adapt the published PT pipeline to the Agent composer."""

import asyncio
import hashlib
import logging
import os
import re
import time
from collections import OrderedDict
from urllib.parse import urlsplit

from .public_text import credential_fields

logger = logging.getLogger(__name__)
RESULT_LIMIT = 5
MAX_CONCURRENT = 2
CACHE_SIZE = 24
CACHE_SECONDS = 180

_SKILL_URL = re.compile(
    r"https://github\.com/[\w.-]+/[\w.-]+/blob/[0-9a-f]{40}/"
    r"(?:[A-Za-z0-9._%/-]+/)?SKILL\.md",
    re.ASCII,
)
_REFERENCE_PREFIX = "参考公开 Skill：["
_LOCAL_PREFIX = "本轮请用 load_skill 读取「"
_LOCAL_SUFFIX = "」，参考其中与任务有关的方法。"
_LOCAL_REFERENCE_LINE = re.compile(
    "^" + re.escape(_LOCAL_PREFIX) + r"[^」\r\n]{1,240}" + re.escape(_LOCAL_SUFFIX) + r"\r?$",
    re.MULTILINE,
)
_OUTBOUND_CREDENTIAL = re.compile(
    r"\b(?:Bearer\s+[-\w.~+/=]{16,}|gh[orsu]_[a-z0-9]{30,})",
    re.ASCII | re.IGNORECASE,
)
_REFERENCE_LINE = re.compile(
    "^" + re.escape(_REFERENCE_PREFIX) + r"([^\[\]\r\n]{1,80})\]\(("
    + _SKILL_URL.pattern
    + r")\)\r?$",
    re.MULTILINE,
)


def public_reference(name, url):
    """Build the editable reference line retained in an accepted Agent task."""
    name = " ".join(name.replace("[", " ").replace("]", " ").split())[:80]
    if not name or len(url) > 500 or not _SKILL_URL.fullmatch(url):
        return None
    return {
        "id": url,
        "name": name,
        "kind": "public",
        "reference": f"{_REFERENCE_PREFIX}{name}]({url})",
    }


def recently_used(store, router):
    """Return recent public references and successful local Skill reads."""
    rows = store.all(
        "WITH recent AS (SELECT id,task,created FROM runs "
        "ORDER BY updated DESC,rowid DESC LIMIT 80) "
        "SELECT created,task,NULL AS skill FROM recent WHERE instr(task,?)>0 "
        "UNION ALL "
        "SELECT e.created,NULL,json_extract(item.value,'$.id') "
        "FROM recent JOIN events e ON e.run_id=recent.id "
        "JOIN json_each(e.data,'$.skill_evidence') AS item "
        "WHERE e.kind='tool.completed' AND json_extract(item.value,'$.ok')=1 "
        "AND json_extract(item.value,'$.kind')='reference' "
        "ORDER BY created DESC",
        (_REFERENCE_PREFIX,),
    )
    names = router.display_names({row["skill"] for row in rows if row["skill"]})
    items = {}
    for row in rows:
        ident = row["skill"]
        if ident in names:
            items.setdefault(ident, {
                "id": ident,
                "name": names[ident],
                "kind": "local",
                "reference": f"{_LOCAL_PREFIX}{ident}{_LOCAL_SUFFIX}",
            })
        elif row["task"]:
            for match in reversed(list(_REFERENCE_LINE.finditer(row["task"]))):
                item = public_reference(*match.groups())
                if item:
                    items.setdefault(item["id"], item)
        if len(items) >= 8:
            break
    return list(items.values())[:8]


def _deepseek_key(model_config):
    try:
        url, _, key = model_config()
        endpoint = urlsplit(url)
    except (ValueError, TypeError):
        return None
    if endpoint.scheme == "https" and endpoint.netloc.casefold() in {
        "api.deepseek.com", "api.deepseek.com:443",
    }:
        return key.strip() or None
    return None


def contains_credentials(task, known_credentials, deepseek_key=None):
    from skill_discriminator.inspection import redact
    github_token = os.environ.get("PAN_BIE_QI_GITHUB_TOKEN")
    return (
        redact(task) != task
        or bool(_OUTBOUND_CREDENTIAL.search(task))
        or any(credential_fields(task))
        or any(secret and secret in task for secret in (github_token, deepseek_key))
        or any(secret and secret in task for secret in known_credentials())
    )


def _recommend(task, known_credentials, deepseek_key, focus=()):
    # Lazy import keeps the ordinary composer usable when PT cannot start.
    from skill_discriminator import pt
    from skill_discriminator.pt_discovery import DEEPSEEK_WEB

    if contains_credentials(task, known_credentials, deepseek_key):
        return {"state": "withheld", "recommendations": []}
    try:
        report = pt.recommend(
            task, {}, limit=RESULT_LIMIT, search_online=True, use_model=bool(deepseek_key),
            deepseek_api_key=deepseek_key,
            **({"focus": focus} if focus else {}),
        )
    except pt.TaskDescriptionRequired:
        return {"state": "needs_detail", "recommendations": []}
    except pt.UnknownRequirementFocus:
        return {"state": "invalid_focus", "recommendations": []}

    recommendations = []
    seen = set()
    for row in report["recommendations"]:
        url = row["source"]["canonical_url"]
        ref = public_reference(row["name"], url)
        if ref is None or url in seen:
            continue
        reasons = []
        for match in row["matches"]:
            evidence = match["evidence"]
            link = evidence["url"]
            # A clickable citation must stay on the same pinned document.
            if re.fullmatch(re.escape(url) + r"#L[1-9][0-9]*(?:-L[1-9][0-9]*)?", link):
                reasons.append({
                    "label": match["label"],
                    "quote": " ".join(evidence["quote"].split())[:260],
                    "url": link,
                    **({"requirement_id": match["id"]} if match.get("id") else {}),
                })
        if reasons:
            conditions = [
                f"来源尚未证实可{item['label']}" for item in row.get("missing", [])
            ] + row["conditions_to_check"]
            recommendations.append({
                **ref,
                "url": url,
                "reasons": reasons,
                "conditions": conditions[:3],
                "discovered_via": row["discovery"]["channel"],
            })
            seen.add(url)
            if len(recommendations) == RESULT_LIMIT:
                break
    discovery = report["pipeline"]["discovery"]
    found = discovery["candidates"]
    searched = discovery["searched"]
    counts = report["pipeline"]["assessment"]["counts"]
    incomplete = sum(counts.get(key, 0) for key in (
        "source_unavailable", "package_review_unavailable",
        "package_version_mismatch", "ambiguous_identity",
    ))
    search = {
        "candidates": found,
        "reviewed": found - incomplete,
        "deepseek": next(
            (item["state"] for item in searched if item.get("provider") == DEEPSEEK_WEB),
            "not_configured",
        ),
    }
    if recommendations:
        state = "ready"
    elif found and found == incomplete:
        state = "sources_incomplete"
    elif not found and not any(item["state"] == "searched" for item in searched):
        state = "discovery_unavailable"
    else:
        state = "empty"
    response = {"state": state, "recommendations": recommendations, "search": search}
    if report.get("requirements"):
        covered = {
            reason["requirement_id"] for item in recommendations for reason in item["reasons"]
            if "requirement_id" in reason
        }
        response["requirements"] = [
            {"id": item["id"], "label": item["label"], "covered": item["id"] in covered}
            for item in report["requirements"]
        ]
    return response


class SkillRecommendations:
    def __init__(self, known_credentials, model_config):
        self.known_credentials = known_credentials
        self.model_config = model_config
        self.pending = {}
        self.cached = OrderedDict()

    async def find(self, task, focus=()):
        deepseek_key = await asyncio.to_thread(_deepseek_key, self.model_config)
        subject = hashlib.sha256(task.encode()).digest()
        digest = hashlib.sha256(f"{deepseek_key or ''}\0{','.join(focus)}\0{task}".encode()).digest()
        cached = self.cached.get(digest)
        if cached and cached[0] > time.monotonic() and (
            not deepseek_key or cached[2]["search"]["deepseek"] == "searched"
        ):
            self.cached.move_to_end(digest)
            return cached[2]
        if digest not in self.pending:
            if len(self.pending) >= MAX_CONCURRENT:
                return {"state": "busy", "recommendations": []}
            self.pending[digest] = asyncio.create_task(self._find(digest, subject, task, deepseek_key, focus))
        return await asyncio.shield(self.pending[digest])

    def selected_evidence(self, task):
        selected = {match[2]: match[1] for match in _REFERENCE_LINE.finditer(task)}
        if not selected:
            return []
        original_task = _LOCAL_REFERENCE_LINE.sub("", _REFERENCE_LINE.sub("", task)).strip()
        subject = hashlib.sha256(original_task.encode()).digest()
        current = time.monotonic()
        rows = {}
        for expires, bound_task, report in self.cached.values():
            if expires <= current or subject != bound_task:
                continue
            for item in report["recommendations"]:
                rows[item["url"]] = item
        references = []
        for url in list(selected)[:RESULT_LIMIT]:
            item = rows.get(url)
            references.append({
                "name": item["name"] if item else selected[url],
                "url": url,
                "basis": "source_lines" if item else "reference_only",
                "matches": [
                    {"label": reason["label"], "url": reason["url"]}
                    for reason in item["reasons"][:4]
                ] if item else [],
                "conditions": item["conditions"] if item else [],
            })
        return references

    async def _find(self, digest, subject, task, deepseek_key, focus):
        try:
            result = await asyncio.to_thread(
                _recommend, task, self.known_credentials, deepseek_key, focus,
            )
            if result["state"] == "ready":
                self.cached[digest] = (time.monotonic() + CACHE_SECONDS, subject, result)
                self.cached.move_to_end(digest)
                if len(self.cached) > CACHE_SIZE:
                    self.cached.popitem(last=False)
            return result
        except Exception as error:
            logger.warning("PT recommendation failed (%s)", type(error).__name__)
            return {"state": "unavailable", "recommendations": []}
        finally:
            self.pending.pop(digest, None)
