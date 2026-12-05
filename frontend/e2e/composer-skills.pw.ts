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

test("五条推荐可横滑和多选，动效遵循系统偏好", async ({
  page,
  request,
}, testInfo) => {
  const names = [
    "Mermaid Flowcharts",
    "Mermaid Diagrams",
    "固定版本的 CI 发布图",
    "Sequence and Deployment Diagrams",
    "可用于离线项目的 Mermaid 分支发布与回滚流程图完整版",
  ];
  const items = names.map((name, index) => {
    const url =
      "https://github.com/example/motion-" +
      testInfo.project.name +
      "-" +
      index +
      "/blob/" +
      "b".repeat(40) +
      "/examples/SKILL.md";
    return {
      id: url,
      name,
      kind: "public",
      reference: "参考公开 Skill：[" + name + "](" + url + ")",
      url,
      reasons: [
        {
          label: "用 Mermaid 生成流程图",
          quote: "Document evidence " + index,
          url: url + "#L9",
        },
      ],
      conditions: ["需要 Mermaid 环境"],
    };
  });
  await page.route("**/api/v1/skills/recommendations", (route) =>
    route.fulfill({ json: { state: "ready", recommendations: items } }),
  );
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const draft = await openAgent(page, request);
  const task = "帮我用 Mermaid 画一次发布和回滚流程";
  await draft.fill(task);
  await page.getByRole("button", { name: "寻找 Skill" }).click();
  const results = page.getByRole("region", { name: "Skill 查找结果" });
  const track = results.getByRole("list", { name: "推荐的 Skill" });
  await expect(results.getByText("5 条", { exact: true })).toBeVisible();
  await expect(track.getByRole("listitem")).toHaveCount(5);
  await expect(track).toHaveCSS("scroll-snap-type", "x mandatory");
  await expect(track).toHaveCSS("scroll-behavior", "smooth");
  const lastCard = track.getByRole("listitem").last();
  await expect(lastCard).not.toHaveAttribute("data-revealed", "");
  const first = track.getByRole("button", { name: "本轮引用 " + names[0] });
  await first.click();

  const next = results.getByRole("button", { name: "下一条 Skill" });
  await next.press("Enter");
  await expect
    .poll(() =>
      track.evaluate((list) => {
        const [firstCard, secondCard] = Array.from(list.children);
        const distance =
          secondCard.getBoundingClientRect().left -
          firstCard.getBoundingClientRect().left;
        return Math.abs(list.scrollLeft - distance);
      }),
    )
    .toBeLessThan(2);
  if (testInfo.project.name === "mobile") {
    const bounds = await track.boundingBox();
    if (!bounds) throw new Error("The recommendation list is not visible.");
    const touch = await page.context().newCDPSession(page);
    const start = bounds.x + bounds.width - 30;
    const y = bounds.y + bounds.height / 2;
    const before = await track.evaluate((list) => list.scrollLeft);
    await touch.send("Input.dispatchTouchEvent", {
      type: "touchStart",
      touchPoints: [{ x: start, y }],
    });
    for (let step = 1; step <= 6; step++) {
      await touch.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: start - (step * (bounds.width - 65)) / 6, y }],
      });
    }
    await touch.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    });
    await touch.detach();
    await expect
      .poll(() => track.evaluate((list) => list.scrollLeft))
      .toBeGreaterThan(before + 30);
  }
  const lastName = names[names.length - 1];
  const last = track.getByRole("button", { name: "本轮引用 " + lastName });
  await last.click();
  await expect(last).toHaveAttribute("aria-pressed", "true");
  await expect(lastCard).toHaveAttribute("data-revealed", "");
  await expect(
    results.getByRole("button", { name: "上一条 Skill" }),
  ).toBeEnabled();
  await expect(
    page.getByRole("group", { name: "本轮引用的 Skill" }),
  ).toContainText(names[0]);
  await expect(
    page.getByRole("group", { name: "本轮引用的 Skill" }),
  ).toContainText(lastName);
  await expect(draft).toHaveValue(task);

  const toggle = track.getByRole("button", {
    name: "证据与使用条件 " + lastName,
  });
  await toggle.press("Enter");
  const evidence = results.getByRole("region", {
    name: lastName + " 的证据与使用条件",
  });
  await expect(evidence).toBeFocused();
  await expect(evidence.getByText("用 Mermaid 生成流程图")).toBeVisible();
  await expect(
    evidence.getByRole("link", { name: "Document evidence 4" }),
  ).toHaveAttribute("href", items[4].url + "#L9");
  await evidence.press("Escape");
  await expect(evidence).toHaveCount(0);
  await expect(toggle).toBeFocused();

  const shimmer = track.locator(".composer-skill-name span").last();
  const float = track.locator(".composer-skill-card").last();
  await expect(shimmer).toHaveCSS("animation-name", "composer-skill-shimmer");
  expect(
    await float.evaluate(
      (card) => getComputedStyle(card, "::before").animationName,
    ),
  ).toBe("composer-skill-float");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(shimmer).toHaveCSS("animation-name", "none");
  expect(
    await float.evaluate(
      (card) => getComputedStyle(card, "::before").animationName,
    ),
  ).toBe("none");
  await expect(track).toHaveCSS("scroll-behavior", "auto");
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    )
    .toBeLessThanOrEqual(1);

  const submitted = submittedRun(page);
  await page.getByRole("button", { name: "发送任务" }).click();
  const response = await submitted;
  expect(response.ok()).toBe(true);
  expect(response.request().postDataJSON().task).toBe(
    [task, items[0].reference, items[4].reference].join("\n\n"),
  );
});

test("补查保留原任务，只发送缺项 ID 并能返回原推荐", async ({
  page,
  request,
}) => {
  const task = "读取两份 PLY 点云并配准，对比误差";
  const original = [
    { id: "point_cloud_registration", label: "做三维点云配准", covered: true },
    { id: "point_cloud_ply", label: "读取 PLY 点云", covered: false },
    { id: "point_cloud_error", label: "评估点云配准误差", covered: false },
  ];
  const seen: unknown[] = [];
  let pause = false;
  let resume!: () => void;
  const paused = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route("**/api/v1/skills/recommendations", async (route) => {
    const payload = route.request().postDataJSON();
    seen.push(payload);
    const focused = Boolean(payload.focus);
    const url =
      "https://github.com/example/" +
      (focused ? "read" : "register") +
      "/blob/" +
      "c".repeat(40) +
      "/SKILL.md";
    const requirement = original[focused ? 1 : 0];
    const name = focused ? "PLY Reader" : "Point Cloud Registration";
    if (pause) await paused;
    await route
      .fulfill({
        json: {
          state: "ready",
          requirements: focused
            ? [{ ...original[1], covered: true }, original[2]]
            : original,
          recommendations: [
            {
              id: url,
              name,
              kind: "public",
              reference: "参考公开 Skill：[" + name + "](" + url + ")",
              url,
              reasons: [
                {
                  label: requirement.label,
                  quote: requirement.label,
                  url: url + "#L3",
                },
              ],
              conditions: [],
            },
          ],
        },
      })
      .catch((error) => {
        if (!pause) throw error;
      });
  });
  const draft = await openAgent(page, request);
  await draft.fill(task);
  await page.getByRole("button", { name: "寻找 Skill" }).click();
  const results = page.getByRole("region", { name: "Skill 查找结果" });
  await expect(results.getByText("文档覆盖 1/3")).toBeVisible();
  await results.getByText("文档覆盖 1/3").click();
  await expect(results.getByText("读取 PLY 点云 · 待核实")).toBeVisible();
  await results.getByRole("button", { name: "补查 2 项待核实能力" }).click();
  const find = page.getByRole("button", { name: "寻找 Skill" });
  await expect(find).toBeFocused();
  await expect(results.getByRole("link", { name: "PLY Reader" })).toBeVisible();
  await expect(results.getByText("补查依据 1/2")).toBeVisible();
  expect(seen).toEqual([
    { task },
    { task, focus: ["point_cloud_ply", "point_cloud_error"] },
  ]);
  await results.getByRole("button", { name: "返回原推荐" }).click();
  await expect(find).toBeFocused();
  await expect(
    results.getByRole("link", { name: "Point Cloud Registration" }),
  ).toBeVisible();
  await expect(draft).toHaveValue(task);
  expect(seen).toHaveLength(2);
  try {
    pause = true;
    await results.getByRole("button", { name: "补查 2 项待核实能力" }).click();
    await expect.poll(() => seen.length).toBe(3);
    await results.getByRole("button", { name: "停止等待 Skill 查找" }).click();
    await expect(
      results.getByRole("link", { name: "Point Cloud Registration" }),
    ).toBeVisible();
    await expect(find).toBeFocused();
  } finally {
    resume();
  }
});

test("直接发送时可走本机流程并看到验收回执", async ({ page, request }) => {
  const draft = await openAgent(page, request);
  let lookups = 0;
  page.on("request", (attempt) => {
    if (new URL(attempt.url()).pathname === "/api/v1/skills/recommendations")
      lookups++;
  });
  await draft.fill("用 Mermaid 画一张流程图：提交 → 测试 → 发布");
  const submitted = submittedRun(page);
  await page.getByRole("button", { name: "发送任务" }).click();
  expect((await submitted).ok()).toBe(true);
  await expect(
    page.getByText("Mermaid 顺序流程图 · 已完成本机校验"),
  ).toBeVisible();
  await expect(page.getByText("3 个步骤")).toBeVisible();
  await expect(page.getByText("2 条顺序连线")).toBeVisible();
  expect(lookups).toBe(0);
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
