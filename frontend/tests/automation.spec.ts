import { test, expect } from "@playwright/test";
test("webhook routes one branch, AI preview stays a draft, schedule fires automatically", async ({
  page,
  request,
}) => {
  test.setTimeout(105000);
  const base = "http://localhost:8000/api/v1/";
  const account = await request.post(base + "local/register", {
    data: {
      email: "qa" + Date.now() + "@example.org",
      password: "automated-test-only",
    },
  });
  expect(account.ok()).toBeTruthy();
  const token = (await account.json()).access_token;
  const auth = { Authorization: "Bearer " + token };
  const space = (
    await (await request.get(base + "workspaces", { headers: auth })).json()
  )[0];
  const headers = { ...auth, "X-Workspace": space.id };
  function node(
    id: string,
    type: string,
    config: Record<string, unknown> = {},
  ) {
    return {
      id,
      type,
      position: { x: 0, y: 0 },
      data: { label: type, config },
    };
  }
  const graph = {
    name: "Webhook routing",
    nodes: [
      node("start", "webhook_trigger"),
      node("choose", "if_else", {
        conditions: [{ left: "{{trigger.body.amount}}", op: "gt", right: 1 }],
      }),
      node("yes", "if_else", {
        conditions: [{ left: "{{input.matched}}", op: "true" }],
      }),
      node("no", "if_else"),
    ],
    edges: [
      { id: "a", source: "start", target: "choose" },
      { id: "b", source: "choose", sourceHandle: "true", target: "yes" },
      { id: "c", source: "choose", sourceHandle: "false", target: "no" },
    ],
  };
  async function publish(data: object) {
    const create = await request.post(base + "workflows", { headers, data });
    expect(create.ok()).toBeTruthy();
    const url = base + "workflows/" + (await create.json()).id;
    expect(
      (await request.post(url + "/activate", { headers })).ok(),
    ).toBeTruthy();
    return url;
  }
  const hook = await publish(graph);
  const link = (await (await request.get(hook, { headers })).json()).links.live;
  const id = (await (await request.post(link, { data: { amount: 4 } })).json())
    .id;
  const read = async () =>
    (await request.get(base + "executions/" + id, { headers })).json();
  await expect.poll(async () => (await read()).status).toBe("succeeded");
  expect(
    (await read()).steps.find((s: { node_id: string }) => s.node_id === "no")
      .status,
  ).toBe("skipped");
  await request.post(hook + "/deactivate", { headers });
  const schedule = await publish({
    name: "Minute check",
    nodes: [node("start", "schedule_trigger", { cron: "* * * * *" })],
    edges: [],
  });
  try {
    await page.goto("/");
    await page.evaluate((t) => sessionStorage.setItem("token", t), token);
    await page.route("**/api/v1/ai/generate-workflow", (route) =>
      route.fulfill({ json: { graph: { ...graph, schemaVersion: 1 } } }),
    );
    await page.goto("/workflows/new?ai=1");
    await page
      .getByPlaceholder(/Describe the workflow/)
      .fill("Route leads by webhook");
    await page.getByText("Generate preview").click();
    await expect(page.getByText("Apply to canvas")).toBeVisible();
    await expect(page.locator(".tile")).toHaveCount(0);
    await page.getByText("Apply to canvas").click();
    await expect(page.locator(".tile")).toHaveCount(4);
    await expect
      .poll(
        async () => {
          const jobs = await request.get(base + "executions", { headers });
          return (await jobs.json()).some(
            (j: { trigger_type: string; status: string }) =>
              j.trigger_type === "schedule" && j.status === "succeeded",
          );
        },
        { timeout: 80000, intervals: [1500, 3000] },
      )
      .toBeTruthy();
  } finally {
    await request.post(schedule + "/deactivate", { headers });
  }
});
