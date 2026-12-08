import { expect, test } from "@playwright/test";
import { ACCOUNTS, signIn } from "./helpers";

for (const [role, email] of [["student", "ananya.menon.911@campushub.example.com"], ["administrator", ACCOUNTS.registrar]]) {
  test(`${role} has no elective module or accessible direct routes`, async ({ page }) => {
    await signIn(page, email);
    await expect(page.locator('a[href*="elective"]')).toHaveCount(0);
    for (const path of ["/academics/electives", "/academics/open-electives", "/academics/core-electives/1", "/admin/elective-rounds", "/admin/electives"]) {
      await page.goto(path);
      await expect(page.getByText("Page not found", { exact: true })).toBeVisible();
      await expect(page.locator('a[href*="elective"]')).toHaveCount(0);
    }
    await page.goto(role === "student" ? "/academics/nptel" : "/admin/nptel");
    await expect(page.getByText("Page not found", { exact: true })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: /NPTEL|NCC/ }).first()).toBeVisible();
  });
}
