import { test, expect } from "@playwright/test";
test("public task form works at desktop and mobile widths", async ({
  page,
  request,
}) => {
  const base = "http://localhost:8000/api/v1/";
  const account = await request.post(base + "local/register", {
    data: {
      email: "form-qa-" + Date.now() + "@example.org",
      password: "automated-test-only",
    },
  });
  const auth = {
    Authorization: "Bearer " + (await account.json()).access_token,
  };
  const spaces = await (
    await request.get(base + "workspaces", { headers: auth })
  ).json();
  const headers = { ...auth, "X-Workspace": spaces[0].id };
  const templates = await (await request.get(base + "templates")).json();
  const t = templates.find(
    (x: { name: string }) => x.name === "Task request form",
  );
  const f = await (
    await request.post(base + "templates/" + t.id + "/use", { headers })
  ).json();
  const url = base + "workflows/" + f.id;
  try {
    expect(
      (await request.post(url + "/activate", { headers })).ok(),
    ).toBeTruthy();
    const link = (await (await request.get(url, { headers })).json()).links
      .form;
    for (const width of [1280, 380]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(link.replace("localhost:3000", "127.0.0.1:3000"));
      await page.getByLabel("Your name").fill("Form test");
      await page.getByLabel("Email").fill("test@example.org");
      await page.getByLabel("Task title").fill("Check form " + width);
      await page.getByRole("button", { name: "Submit", exact: true }).click();
      await expect(page.getByRole("status")).toContainText("received");
    }
    await expect
      .poll(
        async () =>
          (await (await request.get(base + "tasks", { headers })).json())
            .length,
      )
      .toBe(2);
  } finally {
    await request.delete(url, { headers });
  }
});
