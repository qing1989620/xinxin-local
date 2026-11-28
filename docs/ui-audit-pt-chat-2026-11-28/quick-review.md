# Agent 输入框快速审查

本次快速审查覆盖 Agent 的 Skill 查找、结果、近期记录、引用标签及发送入口。比较基线为 `dd4fc69`，代码验证头为 `d5a0efc`，使用 Windows 上的 Microsoft Edge 与隔离测试账户。其余页面、真实手机软键盘、读屏软件和局域网手机访问留待实际设备复验。[BadGoods 前端审查指南](https://github.com/BadbotAI/BadGoods/blob/76d20b19c8b2a6513d1516d42fdcc42a2b8c394f/skills/review-frontend-production/SKILL.md)

## 界面和交互

| 场景 | 实测证据 |
| --- | --- |
| 用户输入后选择查找 | 浏览器测试观察到点击只提交当前任务文本。编辑提示词时旧结果退出，等待时可以直接发送。 |
| 查看推荐与选择 | 推荐展示任务匹配、仓库和固定提交的文档行。引用标签支持添加和移除，任务请求包含完整引用，输入框保留正文。键盘移除标签后，焦点回到输入框。 |
| 复用历史 | 已提交的公开引用可以从近期区再次选择。桌面和手机视口均验证交互，减少动态效果模式关闭光效。 |
| 公开来源异常 | 匿名 GitHub 触发限流，另一次检索在 PT 的核查窗口内未取全来源。页面展示可重试状态，任务发送仍可操作。 |

快速审查发现移动整个历史条会让点击命中不稳定，两种视口的自动化测试都复现了这个问题。最终只移动背景光效。手机视口也暴露了长来源链接占据正文的问题，现用输入框内的引用标签呈现。两项均在对应浏览器场景复验。

## 验证结果

- 前端生产构建通过，Vitest 78 项通过。与本功能有关的 Playwright 浏览器回归共 8 项，包含桌面和手机视口及原有 SkillNet 路线。自动化使用合成任务响应。
- 真实联网抽测用「用 Playwright 测试网页」返回 Microsoft 的 `playwright-cli`，并在桌面和模拟手机视口核对证据链接及选用过程。一次桌面冷查询约 18.9 秒，相同请求在同一进程缓存内约 0.07 秒。引用标签版本的再次实测分别约 11.9 秒和 0.08 秒。[固定版本证据](https://github.com/microsoft/playwright-cli/blob/dc5f4d5616ab5a28ded12fd7101a4d49bd59a820/skills/playwright-cli/SKILL.md#L3)
- 「用 openpyxl 生成 Excel 工作簿和公式」约 21.1 秒，返回三个候选，首选 `xlsx-generator` 的匹配项为输出工作簿与处理公式。浏览器验证使用桌面 1440 像素宽和手机 390 像素宽的视口。联网查找使用公开来源核查，模型调用关闭。[首选 Skill 来源](https://github.com/jwynia/agent-skills/blob/e02ec7e226a6e4f8419fd3b88a1d8e472d421b32/skills/general/document-processing/spreadsheet/xlsx-generator/SKILL.md)
- 后端全量回归 523 通过、2 跳过、1 失败。失败位于依赖 Caddy 的局域网分支，本机环境未安装该组件。同一用例的启动日志确认后端和前端均能通过原启动脚本在环回地址启动，并能复用当前构建。`pip check` 和启动器的离线依赖验证通过，本机 SkillNet 接口确认完整加载 1881 项。
