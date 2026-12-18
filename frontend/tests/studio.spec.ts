import { test, expect } from "@playwright/test";
test("create a connected workflow, run and reload", async ({ page }) => {
  page.on("pageerror", (e) => console.log("Page error", e.message));
  page.setDefaultTimeout(12000);
  await page.goto("/");
  await page.getByText("Run demo").waitFor();
  await page.screenshot({ path: ".cache/landing.png" });
  await page.getByText("Run demo").click();
  await page.getByText("Get Started Free").click();
  await page
    .locator("input[type=email]")
    .fill("qa" + Date.now() + "@example.org");
  await page.locator("input[type=password]").fill("automated-test-only");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByText("Skip", { exact: true }).click();
  await expect(page.getByText("Create workflow", { exact: true })).toBeVisible({
    timeout: 15000,
  });
  await page.goto("/settings/workspace");
  await page.locator("form").nth(1).locator("input").fill("Studio tests");
  await page.getByText("Create workspace", { exact: true }).click();
  await expect(page.getByLabel("Workspace", { exact: true })).toContainText(
    "Studio tests",
  );
  await page.goto("/workflows/new");
  await page.getByLabel("Workflow name").fill("Smoke workflow");
  await page
    .getByRole("button", { name: "Manual trigger", exact: true })
    .dragTo(page.locator(".canvas"), { targetPosition: { x: 120, y: 190 } });
  await expect(page.locator(".tile")).toHaveCount(1);
  await page.getByTitle("Connect next node").click();
  await page.getByRole("button", { name: "HTTP request", exact: true }).click();
  await expect(page.locator(".react-flow__edge")).toHaveCount(1);
  await page
    .getByLabel("URL", { exact: true })
    .fill("https://jsonplaceholder.typicode.com/todos/1");
  await page.getByTitle("Save", { exact: true }).click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.screenshot({ path: ".cache/editor.png" });
  page.on("dialog", (d) => d.accept());
  await page.getByText("Execute", { exact: true }).click();
  await expect(page.getByText("Execution console · succeeded")).toBeVisible({
    timeout: 45000,
  });
  await page.locator("summary").last().click();
  await expect(page.locator("footer")).toContainText("userId");
  await page.reload();
  await expect(page.locator(".tile")).toHaveCount(2);
  await page.goto("/executions");
  await expect(page.getByText("Smoke workflow").first()).toBeVisible();
});
