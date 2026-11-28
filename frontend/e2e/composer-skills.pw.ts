import {
  test,
  expect,
  type Page,
  type APIRequestContext,
} from "@playwright/test";

async function openAgent(page: Page, request: APIRequestContext) {
  const login = await request.post("/api/v1/auth/login", {
    data: { name: "BrowserOwner", password: "synthetic-browser-password-123" },
  });
  expect(login.ok()).toBe(true);
  await page.addInitScript(
    (token) => sessionStorage.setItem("xinxin-session", token),
    (await login.json()).token,
  );
  await page.goto("/agent?new=1");
  return page.getByRole("textbox", { name: "给 Agent 的任务" });
}

function submittedRun(page: Page) {
  return page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/v1/runs",
  );
}

test("查找由按钮触发，证据和已经提交的引用可从输入框重用", async ({
  page,
  request,
}, testInfo) => {
  const name = `合成流程图 ${testInfo.project.name}`;
  const source = `https://github.com/example/pt-${testInfo.project.name}/blob/${"a".repeat(40)}/SKILL.md`;
  const reference = `参考公开 Skill：[${name}](${source})`;
  const task = "用 Mermaid 画部署流程图";
  const payloads: unknown[] = [];
  await page.route("**/api/v1/skills/recommendations", async (route) => {
    payloads.push(route.request().postDataJSON());
    await route.fulfill({
      json: {
        state: "ready",
        recommendations: [
          {
            id: source,
            name,
            kind: "public",
            reference,
            url: source,
            reasons: [
              {
                label: "用 Mermaid 生成流程图",
                quote: "Supports Mermaid flowcharts.",
                url: source + "#L7",
              },
            ],
            conditions: ["需要 Mermaid 环境"],
          },
        ],
      },
    });
  });
  const draft = await openAgent(page, request);
  const find = page.getByRole("button", { name: "寻找 Skill" });
  await expect(find).toBeDisabled();
  await draft.fill(task);
  const results = page.getByRole("region", { name: "Skill 查找结果" });
  await expect(results).toHaveCount(0);
  expect(payloads).toEqual([]);

  await find.click();
  await expect(results).toContainText("用 Mermaid 生成流程图");
  expect(payloads).toEqual([{ task }]);
  await results.getByText("证据与使用条件").click();
  await expect(
    results.getByRole("link", { name: "Supports Mermaid flowcharts." }),
  ).toHaveAttribute("href", source + "#L7");
  await expect(results).toContainText("需要 Mermaid 环境");
  await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);

  const chosen = page.getByRole("group", { name: "本轮引用的 Skill" });
  await results.getByRole("button", { name: `本轮引用 ${name}` }).click();
  await expect(chosen).toContainText(name);
  await expect(draft).toHaveValue(task);
  const submitted = submittedRun(page);
  await page.getByRole("button", { name: "发送任务" }).click();
  const response = await submitted;
  expect(response.ok()).toBe(true);
  expect(response.request().postDataJSON().task).toBe(
    `${task}\n\n${reference}`,
  );
  await expect(draft).toHaveValue("");
  await expect(chosen).toHaveCount(0);

  const history = page.getByRole("region", { name: "最近使用的 Skill" });
  await history.getByRole("button", { name }).click();
  await expect(chosen).toContainText(name);
  await expect(draft).toHaveValue("");
  await chosen.getByRole("button", { name: `移除引用 ${name}` }).press("Enter");
  await expect(chosen).toHaveCount(0);
  await expect(draft).toBeFocused();
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    )
    .toBeLessThanOrEqual(1);
  const historyAnimation = () =>
    history.evaluate(
      (element) => getComputedStyle(element, "::before").animationName,
    );
  expect(await historyAnimation()).toBe("composer-skill-flow");
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await historyAnimation()).toBe("none");
  expect(payloads).toHaveLength(1);
});

test("编辑清除旧结果，等待查找时仍可发送普通任务", async ({
  page,
  request,
}) => {
  const payloads: unknown[] = [];
  let release!: () => void;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/v1/skills/recommendations", async (route) => {
    payloads.push(route.request().postDataJSON());
    await held;
    await route
      .fulfill({ json: { state: "empty", recommendations: [] } })
      .catch(() => {});
  });
  try {
    const draft = await openAgent(page, request);
    const find = page.getByRole("button", { name: "寻找 Skill" });
    const results = page.getByRole("region", { name: "Skill 查找结果" });
    const original = "用 React 实现前端界面";
    const revised = "用 Mermaid 绘制部署流程图";
    await draft.fill(original);
    await find.click();
    await expect(results).toContainText("正在检索公开 Skill");
    await expect.poll(() => payloads.length).toBe(1);
    await draft.fill(revised);
    await expect(results).toHaveCount(0);
    await find.click();
    await expect.poll(() => payloads.length).toBe(2);

    const send = page.getByRole("button", { name: "发送任务" });
    await expect(send).toBeEnabled();
    const submitted = submittedRun(page);
    await send.click();
    const response = await submitted;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON().task).toBe(revised);
    await expect(draft).toHaveValue("");
    release();
    await expect(results).toHaveCount(0);
    expect(payloads).toEqual([{ task: original }, { task: revised }]);
  } finally {
    release();
  }
});
