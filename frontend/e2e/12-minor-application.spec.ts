import { expect, test, type Page } from "@playwright/test";
import { apiGet, signIn } from "./helpers";

// A Semester III ICT student withdraws their minor application and applies
// again with a new order; the server holds exactly that order. A minor of the
// student's own department cannot be chosen on the screen, and the server
// refuses it when asked directly.
const STUDENT = "riya.chauhan.031@campushub.example.com";

type Workspace = {
  applications: { minor_program_id: number; preference_order: number; status: string }[];
  programs: { id: number; code: string }[];
};

function card(page: Page, code: string) {
  return page.getByText(code, { exact: true }).first()
    .locator("xpath=ancestor::*[.//button[normalize-space()='Add' or normalize-space()='Remove']][1]");
}

const live = (w: Workspace) => w.applications
  .filter((a) => a.status !== "WITHDRAWN")
  .sort((a, b) => a.preference_order - b.preference_order);

test("a student withdraws and re-applies, and the server holds the new order", async ({ page }) => {
  await signIn(page, STUDENT);
  await page.goto("/academics/minors");

  // Wait for the page's data before deciding: isVisible() does not wait, and
  // on a fresh page the seeded application had not loaded yet.
  await expect(page.getByText("Available minors")).toBeVisible();
  const withdraw = page.getByRole("button", { name: "Withdraw" });
  if (await withdraw.isVisible()) {
    await withdraw.click();
    await page.getByRole("dialog").getByRole("button", { name: "Withdraw" }).click();
    await expect(page.getByText("Application withdrawn.")).toBeVisible();
  }

  // The student's own department's minor is not on offer to them.
  await expect(card(page, "MIN-IOT").getByRole("button", { name: "Add" })).toBeDisabled();

  const order = ["MIN-ROB", "MIN-SSI"];
  for (const code of order) await card(page, code).getByRole("button", { name: "Add" }).click();
  await expect(page.getByText("2 of 3 selected")).toBeVisible();
  await page.getByRole("button", { name: "Submit application" }).last().click();
  await expect(page.getByText("Submitted and awaiting a departmental decision.")).toBeVisible();

  const held = await apiGet<Workspace>(page, "/minors/workspace");
  const codeOf = new Map(held.programs.map((p) => [p.id, p.code]));
  expect(live(held).map((a) => codeOf.get(a.minor_program_id))).toEqual(order);
});

test("the server refuses a minor from the student's own department", async ({ page }) => {
  await signIn(page, STUDENT);
  const before = await apiGet<Workspace>(page, "/minors/workspace");
  const own = before.programs.find((p) => p.code === "MIN-IOT");
  expect(own).toBeTruthy();
  const token = await page.evaluate(() => localStorage.getItem("campushub.access"));

  await page.request.delete("/api/v1/minors/applications", { headers: { Authorization: `Bearer ${token}` } });
  const response = await page.request.post("/api/v1/minors/apply", {
    headers: { Authorization: `Bearer ${token}` },
    data: { preferences: [own!.id] },
  });
  expect([403, 409, 422]).toContain(response.status());
  const after = await apiGet<Workspace>(page, "/minors/workspace");
  expect(live(after).map((a) => a.minor_program_id)).not.toContain(own!.id);
});
