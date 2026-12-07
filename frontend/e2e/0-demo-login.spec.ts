import { expect, test } from "@playwright/test";
import { DEMO_PASSWORD } from "./helpers";

test("a role shortcut signs in directly without submitting the form", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("region", { name: "Demo logins by role" })).toContainText(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Student", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.getByRole("heading", { name: /Good (morning|afternoon|evening)/ })).toBeVisible();
});

test("a demo deep link switches from a previously signed-in role", async ({ page }) => {
  await page.goto("/login?demo=aarav.desai%2E001%40campushub.example.com");
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto("/login?demo=admin%40campushub.example.com");
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.locator("#main-content")).toBeVisible();
  const me = await page.evaluate(async () => {
    const token = sessionStorage.getItem("campushub.access");
    const response = await fetch("/api/v1/auth/me", { headers: { Authorization: `Bearer ${token}` } });
    return response.json();
  });
  expect(me.email).toBe("admin@campushub.example.com");
});

test("unknown demo addresses never submit credentials automatically", async ({ page }) => {
  const signIns: string[] = [];
  page.on("request", request => {
    if (request.url().endsWith("/auth/login")) signIns.push(request.url());
  });
  await page.goto("/login?demo=unknown%40campushub.example.com");
  await expect(page.getByRole("button", { name: "Student", exact: true })).toBeVisible();
  await expect(page.getByLabel("University email")).toHaveValue("");
  expect(signIns).toEqual([]);
});
