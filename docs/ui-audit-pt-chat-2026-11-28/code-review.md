# PT 接入双轴代码审查

固定比较基线为 `dd4fc69f0133c54ee09e55ac1574a05105f836c5`，最终代码头为 `d5a0efc123308c110e2b90867a6ae69dfa6fba23`。需求记录见 [Agent 输入框中的 PT Skill 推荐](../pt-chat-recommendations.md)。[mattpocock 双轴审查指南](https://github.com/mattpocock/skills/blob/49dd158d1076134a641b33efb035946536778336/skills/engineering/code-review/SKILL.md)

~~~text
git diff dd4fc69f0133c54ee09e55ac1574a05105f836c5...d5a0efc123308c110e2b90867a6ae69dfa6fba23
git log dd4fc69f0133c54ee09e55ac1574a05105f836c5..d5a0efc123308c110e2b90867a6ae69dfa6fba23 --oneline
~~~

## Standards

首次只读审查记录三项判断性发现。旧版后端的 404 或 405 现有明确升级提示，对话删除后立即失效本地近期结果，公开引用的写入与提取共用前缀。启动复测另修正固定归档校验，运行时通过已安装分发包中的来源记录比对 SHA-256。Git 属性保留现有语料字节，便于 Windows 干净检出后通过完整性检查。

引用标签改版复核发现一处低优先级的键盘焦点回退。键盘移除标签后现会恢复输入框焦点，浏览器测试覆盖此路径。

## Spec

首次只读审查记录两项发现。近期区现在为公开引用显示链接标记，本地项以实际成功读取为证据。查找在发现已配置密钥或常见 GitHub 令牌格式时停止于本机。复验确认按按钮才触发 PT，选择通过引用标签影响本轮，直接发送仍走现有任务接口。

Standards 共四项，最高 P2。Spec 共两项，最高 P2。运行证据和环境边界见 [快速审查](quick-review.md)。
