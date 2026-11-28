import { BookOpen, Clock3, Link2, Search, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { api, ApiError } from "../api";

export type SkillReference = {
  id: string;
  name: string;
  kind: "local" | "public";
  reference: string;
};

type Recommendation = SkillReference & {
  url: string;
  reasons: { label: string; quote: string; url: string }[];
  conditions: string[];
  discovered_via?: string;
};

const searchMessages = {
  pending: "正在检索公开 Skill，核对来源并匹配本轮任务…",
  empty: "这次没找到证据足够的 Skill。可以补充想要的产出后再找。",
  unavailable: "Skill 查询暂时失败，请重试。",
  discovery_unavailable: "暂时连不上公开搜索服务，请重试。",
  sources_incomplete: "找到了公开候选，GitHub 来源核查暂未完成。",
  unsupported: "更新本地后端后即可查找 Skill。",
  busy: "Skill 查找正在处理其他请求，请稍后再试。",
  withheld: "提示词里检测到凭据。移除凭据后即可联网查找。",
  needs_detail: "写出要处理的内容和想得到的结果，再查找 Skill。",
};

type SearchResult = {
  state: "ready" | Exclude<keyof typeof searchMessages, "pending">;
  recommendations: Recommendation[];
  search?: {
    candidates: number;
    reviewed: number;
    deepseek: string;
  };
};
type SearchState = {
  task: string;
  result: SearchResult | { state: "pending"; recommendations: [] };
};

function searchDescription(result: SearchState["result"]) {
  if (result.state === "ready")
    return `找到 ${result.recommendations.length} 个 Skill`;
  if (result.state === "sources_incomplete" && result.search)
    return `找到了 ${result.search.candidates} 个候选，暂时无法完成 GitHub 来源核查。`;
  if (result.state === "empty" && result.search?.candidates)
    return `查到 ${result.search.candidates} 个候选，PT 判别了 ${result.search.reviewed} 个，目前没有足够匹配的推荐。`;
  if (
    result.state === "discovery_unavailable" &&
    result.search?.deepseek === "balance_unavailable"
  )
    return "DeepSeek 检索额度不足，公开目录也暂时无法访问。";
  return searchMessages[result.state];
}

export default function ComposerSkills({
  draft,
  disabled,
  recent,
  selectedIds,
  onReference,
}: {
  draft: string;
  disabled: boolean;
  recent: SkillReference[];
  selectedIds: string[];
  onReference: (skill: SkillReference) => void;
}) {
  const task = draft.trim();
  const [search, setSearch] = useState<SearchState | null>(null);
  const request = useRef<AbortController | null>(null);
  const findButton = useRef<HTMLButtonElement>(null);
  const panelId = useId();
  const current = !disabled && search?.task === task ? search.result : null;
  const pending = current?.state === "pending";

  useEffect(() => {
    setSearch(null);
    return () => request.current?.abort();
  }, [task, disabled]);

  async function find() {
    if (disabled || pending || !task) return;
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setSearch({ task, result: { state: "pending", recommendations: [] } });
    try {
      const result = await api<SearchResult>("/skills/recommendations", {
        method: "POST",
        body: JSON.stringify({ task }),
        signal: controller.signal,
        timeoutMs: 55000,
      });
      if (!controller.signal.aborted) setSearch({ task, result });
    } catch (error) {
      if (!controller.signal.aborted) {
        const unsupported =
          error instanceof ApiError && [404, 405].includes(error.status);
        setSearch({
          task,
          result: {
            state: unsupported ? "unsupported" : "unavailable",
            recommendations: [],
          },
        });
      }
    } finally {
      if (request.current === controller) request.current = null;
    }
  }

  function close() {
    request.current?.abort();
    setSearch(null);
    findButton.current?.focus();
  }

  return (
    <div className="composer-skills">
      <div className="composer-skills-bar">
        {recent.length > 0 && (
          <section
            className="composer-skill-history"
            aria-label="最近使用的 Skill"
          >
            <span className="composer-skill-history-label">
              <Clock3 size={13} aria-hidden="true" />
              近期 Skill
            </span>
            <div className="composer-skill-history-list">
              {recent.map((skill) => (
                <button
                  key={skill.id}
                  type="button"
                  className="composer-skill-chip"
                  title={
                    skill.kind === "public"
                      ? "本机任务中引用过"
                      : "Agent 成功读取过"
                  }
                  aria-pressed={selectedIds.includes(skill.id)}
                  disabled={disabled}
                  onClick={() => onReference(skill)}
                >
                  {skill.kind === "public" && (
                    <Link2
                      size={12}
                      className="composer-skill-reference-icon"
                      aria-hidden="true"
                    />
                  )}
                  {skill.name}
                </button>
              ))}
            </div>
          </section>
        )}
        <button
          ref={findButton}
          type="button"
          className="composer-find-skill"
          onClick={() => void find()}
          aria-controls={current ? panelId : undefined}
          aria-disabled={pending || undefined}
          disabled={disabled || !task}
          title="依据当前提示词联网查找公开 Skill"
        >
          <Search size={15} aria-hidden="true" />
          寻找 Skill
        </button>
      </div>
      <p className="composer-skill-status" role="status">
        {current && searchDescription(current)}
      </p>
      {current && (
        <section
          className="composer-skill-results"
          id={panelId}
          aria-label="Skill 查找结果"
        >
          <div className="composer-skill-results-header">
            {current.state === "ready" ? (
              <strong>推荐 Skill</strong>
            ) : (
              <span>{searchDescription(current)}</span>
            )}
            <button
              className="icon-button"
              type="button"
              aria-label={
                pending ? "停止等待 Skill 查找" : "收起 Skill 查找结果"
              }
              onClick={close}
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
          {current.state === "ready" && (
            <ul className="composer-skill-results-list">
              {current.recommendations.map((skill) => (
                <li key={skill.id}>
                  <div className="composer-skill-result">
                    <div>
                      <a href={skill.url} target="_blank" rel="noreferrer">
                        {skill.name}
                      </a>
                      <span className="composer-skill-source">
                        {new URL(skill.url).pathname
                          .split("/")
                          .slice(1, 3)
                          .join("/")}
                      </span>
                      <p>
                        {skill.reasons
                          .map((reason) => reason.label)
                          .join(" · ")}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="composer-skill-chip"
                      aria-label={`本轮引用 ${skill.name}`}
                      aria-pressed={selectedIds.includes(skill.id)}
                      onClick={() => onReference(skill)}
                    >
                      <BookOpen size={13} aria-hidden="true" />
                      {selectedIds.includes(skill.id) ? "已加入" : "加入本轮"}
                    </button>
                  </div>
                  <details>
                    <summary>证据与使用条件</summary>
                    {skill.discovered_via === "DeepSeek Web" && (
                      <small>由 DeepSeek 模型联网找到</small>
                    )}
                    <ul className="composer-skill-evidence">
                      {skill.reasons.map((reason, index) => (
                        <li key={`${reason.url}:${index}`}>
                          <a href={reason.url} target="_blank" rel="noreferrer">
                            {reason.quote || reason.label}
                          </a>
                        </li>
                      ))}
                      {skill.conditions.map((condition) => (
                        <li key={condition}>{condition}</li>
                      ))}
                    </ul>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
