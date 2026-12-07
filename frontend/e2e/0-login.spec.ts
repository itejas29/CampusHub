import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test("login requires credentials and has no public role shortcuts", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByLabel("University email")).toBeVisible();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("autocomplete", "current-password");
  await expect(page.getByRole("region", { name: "Demo logins by role" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "All accounts" })).toHaveCount(0);
  await signIn(page, "aarav.desai.001@campushub.example.com");
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.getByText("Cumulative CPI", { exact: true })).toHaveCount(0);
});

test("old demo links never submit credentials automatically", async ({ page }) => {
  let submitted = false;
  page.on("request", request => {
    if (request.url().includes("/auth/login") && request.method() === "POST") submitted = true;
  });
  await page.goto("/login?demo=admin%40campushub.example.com");
  await expect(page.getByRole("heading", { name: "Sign in to CampusHub" })).toBeVisible();
  await expect(page.getByLabel("University email")).toHaveValue("");
  expect(submitted).toBe(false);
});


test("department head can browse students and open every profile section", async ({ page }) => {
  await signIn(page, "neha.kapoor@campushub.example.com");
  await page.getByRole("link", { name: "All students", exact: true }).click();
  await expect(page.getByRole("columnheader", { name: "Group", exact: true })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "CPI", exact: true })).toHaveCount(0);
  await page.getByPlaceholder("Name, roll number or email").fill("aarav.desai.001");
  await page.getByRole("link", { name: "Aarav Desai" }).click();
  await expect(page.getByRole("heading", { name: "Aarav Desai" })).toBeVisible();
  for (const name of ["Academic", "Internship", "Documents", "Evaluation", "Mentor"]) {
    await expect(page.getByRole("tab", { name: new RegExp(`^${name}`) })).toBeVisible();
  }
});
