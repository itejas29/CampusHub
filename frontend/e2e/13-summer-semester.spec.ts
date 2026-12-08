import { expect, test, type Page } from "@playwright/test";
import { signIn } from "./helpers";

// Simulate promotion in the browser while keeping the isolated seeded API's
// older programme response. This also checks the UI's defence against stale data.
async function semesterInBrowser(page: Page, semester: number) {
  for (const path of ["me", "login"]) {
    await page.route(`**/api/v1/auth/${path}`, async route => {
      const response = await route.fetch();
      const body = await response.json();
      const user = path === "login" ? body.user : body;
      if (user.student) user.student.current_semester = semester;
      await route.fulfill({ response, json: body });
    });
  }
}

for (const semester of [6, 7, 8]) {
  test(`Summer is upcoming only for Semester VI, student is in ${semester}`, async ({ page }) => {
    await semesterInBrowser(page, semester);
    await page.route("**/api/v1/internships/programs", async route => {
      const response = await route.fetch();
      const programs = await response.json();
      for (const program of programs) if (program.type === "SUMMER") {
        program.can_enroll = false;
        program.my_enrollment_id = null;
        program.enroll_blocked_reason = "Registration is not open for this programme.";
      }
      await route.fulfill({ response, json: programs });
    });
    await signIn(page, "meera.joshi.004@campushub.example.com");
    await page.goto("/internships");
    await expect(page.getByRole("heading", { name: "My internships", exact: true })).toBeVisible();
    const coming = page.locator("section").filter({ has: page.getByRole("heading", { name: "Coming up", exact: true }) });
    if (semester === 6) await expect(coming.getByText("Summer Internship", { exact: true })).toBeVisible();
    else await expect(coming.getByText("Summer Internship", { exact: true })).toHaveCount(0);
  });
}

test("Semester VII keeps an existing Summer Internship record", async ({ page }) => {
  await semesterInBrowser(page, 7);
  await signIn(page, "aarav.desai.001@campushub.example.com");
  await page.goto("/internships");
  const records = page.locator("section").filter({ has: page.getByRole("heading", { name: "My internships", exact: true }) });
  await expect(records.getByText("SI-2025", { exact: true })).toBeVisible();
});
