# Agent 输入框中的 PT Skill 推荐

PT 初次接入已验收并发布到 `main`，集成前的比较基线为 `dd4fc69f0133c54ee09e55ac1574a05105f836c5`。五条推荐和卡片动效在 `develop` 上验收。[PT 源码](https://github.com/qing1989620/pan-bie-qi) · [PT 中文论文与 Xinxin 实测](https://github.com/qing1989620/pan-bie-qi/blob/main/docs/pt-framework-paper.pdf)

- 用户写好提示词后，可以选择「寻找 Skill」或使用现有发送按钮。点击查找调用独立项目 `pan-bie-qi` 固定版本的检索、判别和推荐流程。本版返回最多五条有证据的公开 Skill，实际数量以核查结果为准。
- 推荐区显示结果总数，可点击左右箭头或横滑。每张卡都有匹配用途、GitHub 来源、证据入口和选用按钮。选用多条后，发送会带上各条固定提交的引用。系统的「减少动态效果」偏好会关闭入场、浮动和流光。
- 推荐可作为可移除的引用标签加入本轮任务，提示词正文可继续编辑。Agent 按既有运行环境和权限完成任务。
- 输入框上方提供可横向滚动的半透明最近使用区。最近活动来自本机已提交任务和技能调用记录，支持再次加入提示词。
- 查找的等待、无可信候选、网络故障和凭据保护各有可辨识的状态，普通发送仍可使用。输入框、权限、对话和运行状态沿用 Xinxin 的现有机制。

## 试用

在干净检出的 `develop` 工作副本运行仓库的 `Start-Xinxin-Local.ps1`。依赖锁文件绑定 PT 1.9.0 的公开源码提交与归档哈希。进入 Agent，输入「用 Mermaid 画 CI/CD 发布流程图」后点击「寻找 Skill」。推荐里的「证据与使用条件」可展开，链接指向 GitHub 固定提交中的原文行。点「加入本轮」会显示可移除的引用标签，发送时将完整引用连同正文提交给 Agent。[固定 PT 源码](https://github.com/qing1989620/pan-bie-qi/tree/1bd7ebdccd89f274555cf1fa31832ee958d3bb8a)

### 本机流程和补查

- 输入「用 Mermaid 画一张流程图：提交 → 测试 → 发布」并直接发送。Agent 交付 Mermaid 源码，核对 3 个节点和 2 条顺序连线，并登记 `.mmd` 文件。另可附上一份 CSV/TSV 并发送「检查这份 CSV 的空值和重复行」，或附上一份 `.diff`/`.patch` 并发送「检查代码变更」。这三个已支持的输入走本机流程，需要的数据缺失时会给出补充提示。
- 「寻找 Skill」同时展示任务级的文档依据和还待核实的能力。点击「补查」会保留原任务，只用这些能力生成查询和筛选依据。可以返回原推荐，已加入本轮的引用继续可用。
- 发送公开引用时，Agent 可拿到本机缓存中与当前任务、固定链接匹配的能力标签和原文行。回复过程区把公开引用与本机流程实测分开显示。权限、工具选择和产物验收仍按宿主规则确定。

联网复用 Xinxin 配置的官方 DeepSeek 模型密钥。显式查找使用 `deepseek-flash` 的 `deepseek_web_search` 工具，最多发送一次模型请求。模型只收到当前任务的前 700 字和 PT 提取的能力关键词。PT 只从真实工具结果中采集 GitHub 链接，同时使用 skills.sh 的候选。模型计费用量以 DeepSeek 返回的 token 数为准。相同搜索近期可复用结果。[DeepSeek 模型联网工具](https://api-docs.deepseek.com/guides/web_tools/)

查找、固定提交、开源许可、任务匹配和包内证据处理都在后端完成。公开目录可以在模型暂时不可用时独立提供候选。输入框展示通过 PT 核验的推荐和使用依据。Agent 执行任务时，由本地 SkillNet 继续负责技能路由。GitHub 匿名接口遇到限流时，可在本机 `backend/.env` 配置只具公共仓库读取权限的 `PAN_BIE_QI_GITHUB_TOKEN`，再重启后端。

最近使用区从最近更新的 80 个任务及其工具事件中取最多八个去重条目。带链接图标的公开 Skill 来自已提交的引用。本地 Skill 来自 Agent 实际成功读取的事件。对话永久删除后，前端重新读取历史。

## 2026 年 11 月 28 日试用复核

- PT 1.8.3 在 Xinxin 输入框对点云任务返回三条有配准依据的建议。其中的 PLY 读入与误差评估均缺少来源证据。此次输入时的查询次数为 0，点击查找为 1，选用首条后输入框显示可移除的「本轮引用」。[复测记录](https://github.com/qing1989620/pan-bie-qi/blob/main/docs/results/pt-xinxin-live-2026-11-28.json)
- 旧版对 Mermaid 发布流程图和 PLY 点云配准返回同一条核查失败提示。用 PT 1.8.2 做的浏览器复测中，Mermaid 返回两条有固定提交证据的推荐，点云配准返回三条具备配准文档证据的推荐。其中一条点云结果来自 DeepSeek 实际执行的模型联网工具。[Mermaid 示例来源](https://github.com/softaworks/agent-toolkit/blob/3027f20f3181758385a1bb8c022d4041dfb4de84/skills/mermaid-diagrams/SKILL.md) · [点云示例来源](https://github.com/HKUDS/CLI-Anything/blob/34f519533bc175d2fe287ab8316b0dd99bb9cc43/cloudanalyzer/agent-harness/cli_anything/cloudanalyzer/skills/SKILL.md)
- 点云回归发现过一个叫 Ply 的界面设计系统被同名关键词误选。PT 现在要求点云语境以及明确的配准、误差或 PLY 读入证据。单纯导出 PLY 的说明无法证明支持 PLY 读入。推荐详情同时提示缺失的任务能力。[误选来源](https://github.com/tknf/ply/blob/6ff574051ce0398c6412395e9ffebde21cc20e62/skills/ply/SKILL.md)
- 本机预览的普通 Agent 运行已接入真实 DeepSeek。浏览器直接提交一个要求分三点回答的任务，模型一次调用返回 288 个字符和三点正文。该任务期间没有发出公开 Skill 查找请求。
- PT 测试 179 项通过，Xinxin 后端相关回归 17 项通过。8 个桌面和手机视口场景均有通过记录，其中一个原有桌面流式路线用例在并行运行时失效，隔离重跑通过。

## 2026 年 12 月 1 日推荐区快审

比较基线为 `7a019809451c0ea5eed973c30e1a27d2851f3b3e`。范围为查找状态、推荐卡片、证据、选用及发送。卡面首次滑入视野时做交错入场、模糊显现、轻浮与名称流光。等待状态采用打字显现、解码和图标序列。选用时有弹簧图标与文字过渡。结果区的固定标题、滚动位置反馈、视差与缩放、横滑与吸附帮助浏览多条建议。近期区的跑马灯移动光层。系统减少动效模式使用静态呈现。

- Standards 审查发现折叠卡片截短理由后，证据展开区缺完整中文标签。已在原文链接上方补齐。Spec 审查发现屏幕外卡片会提前播放，且同一固定来源可能重复返回。已改为首次进入视野播放，并在适配层按固定 URL 去重，两项均有回归覆盖。[双轴审查方法](https://github.com/mattpocock/skills/blob/49dd158d1076134a641b33efb035946536778336/skills/engineering/code-review/SKILL.md)
- Edge 桌面与模拟手机验证了五条推荐、键盘换卡、模拟触屏横滑、多项选用、证据焦点回退及减少动效。生产构建、78 项前端单测、8 项推荐接口测试、10 项推荐与 SkillNet 浏览器场景通过。浏览器用例使用受控五条数据。真机系统键盘和读屏软件待验证。[前端快审方法](https://github.com/BadbotAI/BadGoods/blob/76d20b19c8b2a6513d1516d42fdcc42a2b8c394f/skills/review-frontend-production/SKILL.md)
- 使用 GitHub 已认证的公开读取对 9 条任务实查，7 条返回多个 Skill，单次为 1 至 3 条。点云配准和 Excel 工作簿各返回 3 条。此次实查关闭 DeepSeek 模型调用。
