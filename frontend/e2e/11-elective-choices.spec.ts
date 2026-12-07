import { expect, test, type Page } from "@playwright/test";
import { apiGet, signIn } from "./helpers";

// A Semester IV ICT student in the live Open Elective 1 round (3 to 5 choices)
// changes their ranked list on the screen, and the server holds exactly that
// order. A list shorter than the round's minimum is refused by the server too,
// not only by the disabled button.
const STUDENT = "ananya.menon.911@campushub.example.com";

type Workspace = {
  min_preferences: number;
  offerings: { id: number; course_code: string }[];
  my_preferences: { course_code: string; preference_order: number }[];
};

function card(page: Page, code: string) {
  // The course's card: the nearest box around its code that holds its button.
  return page.getByText(code, { exact: true }).first()
    .locator("xpath=ancestor::*[.//button[normalize-space()='Add' or normalize-space()='Remove']][1]");
}

async function openWorkspace(page: Page): Promise<number> {
  await signIn(page, STUDENT);
  await page.goto("/academics/open-electives");
  await page.getByText("Open Preference Workspace").first().click();
  await expect(page).toHaveURL(/\/academics\/open-electives\/\d+$/);
  return Number(page.url().split("/").pop());
}

test("a student re-ranks their Open Elective choices and the server holds that order", async ({ page }) => {
  const component = await openWorkspace(page);

  // Start from an empty list, whatever the seed left there: wait for the list,
  // then take off the first entry until none is left.
  await expect(page.getByText(/\d of 5 selected/)).toBeVisible();
  const removeButtons = page.getByRole("button", { name: /^Remove [A-Z]/ });
  while (await removeButtons.count()) await removeButtons.first().click();
  await expect(page.getByText("0 of 5 selected")).toBeVisible();

  const order = ["SLS201", "SOM201", "SLS202", "SOM203"];
  for (const code of order.slice(0, 2)) await card(page, code).getByRole("button", { name: "Add" }).click();
  // Below the round's minimum the screen will not submit.
  await expect(page.getByText("Select at least 3 courses before submitting.")).toBeVisible();
  await expect(page.getByRole("button", { name: /Update preferences|Submit preferences/ })).toBeDisabled();

  for (const code of order.slice(2)) await card(page, code).getByRole("button", { name: "Add" }).click();
  await page.getByRole("button", { name: /Update preferences|Submit preferences/ }).click();
  await expect(page.getByText("Your preferences have been recorded.")).toBeVisible();

  const held = await apiGet<Workspace>(page, `/electives/components/${component}/workspace`);
  expect([...held.my_preferences].sort((a, b) => a.preference_order - b.preference_order)
    .map((p) => p.course_code)).toEqual(order);

  // A fresh page shows the same order — it came from the server.
  await page.reload();
  await expect(page.getByText("4 of 5 selected")).toBeVisible();
});

test("the server refuses a list shorter than the round's minimum", async ({ page }) => {
  const component = await openWorkspace(page);
  const before = await apiGet<Workspace>(page, `/electives/components/${component}/workspace`);
  const token = await page.evaluate(() => localStorage.getItem("campushub.access"));

  const tooFew = before.offerings.slice(0, before.min_preferences - 1)
    .map((o, i) => ({ course_offering_id: o.id, preference_order: i + 1 }));
  const response = await page.request.post("/api/v1/electives/preferences", {
    headers: { Authorization: `Bearer ${token}` },
    data: { curriculum_component_id: component, preferences: tooFew },
  });
  expect([409, 422]).toContain(response.status());

  const after = await apiGet<Workspace>(page, `/electives/components/${component}/workspace`);
  expect(after.my_preferences).toEqual(before.my_preferences);
});
