import {
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  FileSearch,
  Link2,
  ListChecks,
  Search,
  X,
} from "lucide-react";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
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
};

const searchMessages = {
  pending: "正在检索公开 Skill，核对来源并匹配本轮任务…",
  empty: "这次没找到证据足够的 Skill。可以补充想要的产出后再找。",
  unavailable: "Skill 查询暂时失败，请重试。",
  discovery_unavailable: "暂时连不上公开搜索服务，请重试。",
  sources_incomplete: "找到了公开候选，GitHub 来源暂时无法核验。",
  unsupported: "更新本地后端后即可查找 Skill。",
  busy: "Skill 查找正在处理其他请求，请稍后再试。",
  withheld: "提示词里检测到凭据。移除凭据后即可联网查找。",
  needs_detail: "写出要处理的内容和想得到的结果，再查找 Skill。",
  invalid_focus: "任务要求已变化，请重新查找全部 Skill。",
};

type Requirement = { id: string; label: string; covered: boolean };

type SearchResult = {
  state: "ready" | Exclude<keyof typeof searchMessages, "pending">;
  recommendations: Recommendation[];
  requirements?: Requirement[];
  search?: {
    deepseek: string;
  };
};
type SearchState = {
  task: string;
  result: SearchResult | { state: "pending"; recommendations: [] };
  previous?: SearchResult;
};

function searchDescription(result: SearchState["result"]) {
  if (result.state === "ready")
    return `找到 ${result.recommendations.length} 个 Skill`;
  if (
    result.state === "discovery_unavailable" &&
    result.search?.deepseek === "balance_unavailable"
  )
    return "DeepSeek 账户额度不足，暂时无法联网查找。";
  return searchMessages[result.state];
}

const recommendationTitle = "推荐 Skill";

function TaskCoverage({
  requirements = [],
  onFocus,
  onBack,
}: {
  requirements?: Requirement[];
  onFocus: (focus: string[]) => void;
  onBack?: () => void;
}) {
  if (!requirements.length && !onBack) return null;
  const gaps = requirements.filter((item) => !item.covered);
  return (
    <div className="composer-skill-coverage">
      {requirements.length > 0 && (
        <details>
          <summary title="针对 PT 已识别的能力">
            {onBack ? "补查依据" : "文档覆盖"}{" "}
            {requirements.length - gaps.length}/{requirements.length}
          </summary>
          <ul>
            {requirements.map((item) => (
              <li key={item.id}>
                {item.label} · {item.covered ? "文档支持" : "待核实"}
              </li>
            ))}
          </ul>
        </details>
      )}
      {onBack ? (
        <button className="composer-skill-chip" type="button" onClick={onBack}>
          返回原推荐
        </button>
      ) : (
        gaps.length > 0 &&
        gaps.length < requirements.length && (
          <button
            className="composer-skill-chip"
            type="button"
            onClick={() => onFocus(gaps.map((item) => item.id))}
          >
            补查 {gaps.length} 项待核实能力
          </button>
        )
      )}
    </div>
  );
}

function RecommendedSkills({
  id,
  skills,
  selectedIds,
  onReference,
  onClose,
  coverage,
}: {
  id: string;
  skills: Recommendation[];
  selectedIds: string[];
  onReference: (skill: SkillReference) => void;
  onClose: () => void;
  coverage?: ReactNode;
}) {
  const panel = useRef<HTMLElement>(null);
  const track = useRef<HTMLUListElement>(null);
  const evidence = useRef<HTMLElement>(null);
  const evidenceButton = useRef<HTMLButtonElement>(null);
  const [expanded, setExpanded] = useState<Recommendation | null>(null);
  const [navigation, setNavigation] = useState({
    previous: false,
    next: false,
  });
  const trackId = id + "-list";
  const evidenceId = id + "-evidence";

  useEffect(() => {
    const list = track.current;
    const region = panel.current;
    if (!list || !region) return;

    const measure = () => {
      const max = list.scrollWidth - list.clientWidth;
      const position = list.scrollLeft;
      const previous = position > 2;
      const next = position < max - 2;
      region.style.setProperty(
        "--skill-scroll-position",
        String(max > 0 ? Math.max(0, Math.min(1, position / max)) : 0),
      );
      setNavigation((current) =>
        current.previous === previous && current.next === next
          ? current
          : { previous, next },
      );
    };

    const reveal = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.intersectionRatio >= 0.55) {
            entry.target.setAttribute("data-revealed", "");
            reveal.unobserve(entry.target);
          }
        }
      },
      { root: list, threshold: 0.55 },
    );
    for (const card of list.children) reveal.observe(card);
    const resize = new ResizeObserver(measure);
    resize.observe(list);
    list.addEventListener("scroll", measure, { passive: true });
    measure();
    return () => {
      reveal.disconnect();
      resize.disconnect();
      list.removeEventListener("scroll", measure);
    };
  }, [skills]);

  useEffect(() => {
    if (expanded) {
      evidence.current?.scrollIntoView({ block: "nearest" });
      evidence.current?.focus({ preventScroll: true });
    }
  }, [expanded]);

  function move(direction: -1 | 1) {
    const list = track.current;
    const card = list?.firstElementChild;
    if (!list || !card) return;
    const gap = Number.parseFloat(getComputedStyle(list).columnGap) || 0;
    list.scrollBy({
      left: direction * (card.getBoundingClientRect().width + gap),
    });
  }

  function closeEvidence() {
    setExpanded(null);
    evidenceButton.current?.focus();
  }

  const scrollable = navigation.previous || navigation.next;

  return (
    <section
      ref={panel}
      id={id}
      className="composer-skill-results composer-skill-results-ready"
      aria-label="Skill 查找结果"
      data-scrollable={scrollable}
    >
      <div className="composer-skill-results-header">
        <div className="composer-skill-results-heading">
          <strong>
            <span className="composer-skill-status">{recommendationTitle}</span>
            {Array.from(recommendationTitle, (character, index) => (
              <span
                key={index}
                aria-hidden="true"
                style={{ "--skill-character": index } as CSSProperties}
              >
                {character}
              </span>
            ))}
          </strong>
          <span className="composer-skill-count">{skills.length} 条</span>
        </div>
        <div className="composer-skill-results-actions">
          {scrollable && (
            <>
              <button
                className="icon-button"
                type="button"
                aria-label="上一条 Skill"
                aria-controls={trackId}
                aria-disabled={!navigation.previous}
                onClick={() => navigation.previous && move(-1)}
              >
                <ChevronLeft size={16} aria-hidden="true" />
              </button>
              <button
                className="icon-button"
                type="button"
                aria-label="下一条 Skill"
                aria-controls={trackId}
                aria-disabled={!navigation.next}
                onClick={() => navigation.next && move(1)}
              >
                <ChevronRight size={16} aria-hidden="true" />
              </button>
            </>
          )}
          <button
            className="icon-button"
            type="button"
            aria-label="收起 Skill 查找结果"
            onClick={onClose}
          >
            <X size={15} aria-hidden="true" />
          </button>
        </div>
      </div>
      {coverage}
      <ul
        id={trackId}
        ref={track}
        className="composer-skill-results-list"
        role="list"
        aria-label="推荐的 Skill"
      >
        {skills.map((skill, index) => {
          const selected = selectedIds.includes(skill.id);
          const showingEvidence = expanded?.id === skill.id;
          const summary = skill.reasons
            .map((reason) => reason.label)
            .join(" · ");
          const source = new URL(skill.url).pathname
            .split("/")
            .slice(1, 3)
            .join("/");
          return (
            <li
              key={skill.id}
              style={{ "--skill-card-order": index } as CSSProperties}
            >
              <article className="composer-skill-card" data-selected={selected}>
                <div className="composer-skill-card-content">
                  <a
                    className="composer-skill-name"
                    href={skill.url}
                    target="_blank"
                    rel="noreferrer"
                    title={skill.name}
                  >
                    <span>{skill.name}</span>
                  </a>
                  <span className="composer-skill-source" title={source}>
                    {source}
                  </span>
                  <p title={summary}>{summary}</p>
                  <div className="composer-skill-card-actions">
                    <button
                      className="composer-skill-details"
                      type="button"
                      aria-label={"证据与使用条件 " + skill.name}
                      aria-expanded={showingEvidence}
                      aria-controls={evidenceId}
                      onClick={(event) => {
                        evidenceButton.current = event.currentTarget;
                        setExpanded(showingEvidence ? null : skill);
                      }}
                    >
                      <ChevronDown size={13} aria-hidden="true" />
                      证据与使用条件
                    </button>
                    <button
                      type="button"
                      className="composer-skill-chip composer-skill-pick"
                      aria-label={"本轮引用 " + skill.name}
                      aria-pressed={selected}
                      onClick={() => onReference(skill)}
                    >
                      {selected ? (
                        <Check size={13} aria-hidden="true" />
                      ) : (
                        <BookOpen size={13} aria-hidden="true" />
                      )}
                      <span
                        className="composer-skill-pick-label"
                        aria-hidden="true"
                      >
                        <span>加入本轮</span>
                        <span>已加入</span>
                      </span>
                    </button>
                  </div>
                </div>
              </article>
            </li>
          );
        })}
      </ul>
      <section
        id={evidenceId}
        ref={evidence}
        className="composer-skill-evidence-panel"
        aria-label={expanded ? expanded.name + " 的证据与使用条件" : undefined}
        hidden={!expanded}
        tabIndex={-1}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            event.stopPropagation();
            closeEvidence();
          }
        }}
      >
        {expanded && (
          <div key={expanded.id}>
            <div className="composer-skill-evidence-heading">
              <strong>{expanded.name}</strong>
              <button
                className="icon-button"
                type="button"
                aria-label="收起证据"
                onClick={closeEvidence}
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
            <ul className="composer-skill-evidence">
              {expanded.reasons.map((reason, index) => (
                <li key={reason.url + ":" + index}>
                  {reason.quote && reason.quote !== reason.label && (
                    <strong className="composer-skill-evidence-label">
                      {reason.label}
                    </strong>
                  )}
                  <a href={reason.url} target="_blank" rel="noreferrer">
                    {reason.quote || reason.label}
                  </a>
                </li>
              ))}
              {expanded.conditions.map((condition, index) => (
                <li key={condition + ":" + index}>{condition}</li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </section>
  );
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

  async function find(focus: string[] = []) {
    if (disabled || pending || !task) return;
    const previous =
      focus.length && current?.state === "ready" ? current : undefined;
    if (previous) findButton.current?.focus();
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    setSearch({
      task,
      result: { state: "pending", recommendations: [] },
      previous,
    });
    try {
      const result = await api<SearchResult>("/skills/recommendations", {
        method: "POST",
        body: JSON.stringify(focus.length ? { task, focus } : { task }),
        signal: controller.signal,
        timeoutMs: 55000,
      });
      if (!controller.signal.aborted) setSearch({ task, result, previous });
    } catch (error) {
      if (!controller.signal.aborted) {
        const unsupported =
          error instanceof ApiError && [404, 405].includes(error.status);
        setSearch({
          task,
          previous,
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
    setSearch(
      pending && search?.previous ? { task, result: search.previous } : null,
    );
    findButton.current?.focus();
  }

  const previous = search?.previous;
  const coverage = current && current.state !== "pending" && (
    <TaskCoverage
      requirements={current.requirements}
      onFocus={(focus) => void find(focus)}
      onBack={
        previous
          ? () => {
              setSearch({ task, result: previous });
              findButton.current?.focus();
            }
          : undefined
      }
    />
  );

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
      {current?.state === "ready" ? (
        <RecommendedSkills
          id={panelId}
          skills={current.recommendations}
          selectedIds={selectedIds}
          onReference={onReference}
          onClose={close}
          coverage={coverage}
        />
      ) : (
        current && (
          <section
            className="composer-skill-results"
            id={panelId}
            aria-label="Skill 查找结果"
          >
            <div className="composer-skill-results-header">
              <div
                className="composer-skill-search-message"
                data-pending={pending}
              >
                {pending && (
                  <span
                    className="composer-skill-search-frames"
                    aria-hidden="true"
                  >
                    <Search size={15} />
                    <FileSearch size={15} />
                    <ListChecks size={15} />
                  </span>
                )}
                <span>{searchDescription(current)}</span>
              </div>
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
            {coverage}
          </section>
        )
      )}
    </div>
  );
}
