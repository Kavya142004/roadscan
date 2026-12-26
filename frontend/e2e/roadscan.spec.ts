import { expect, test } from "@playwright/test";

const password = "correct-horse-battery";
const demoPassword = process.env.DEMO_PASSWORD ?? "demo-pass-12345";

test("a citizen checks a road and finds it on the map", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Test Citizen");
  await page.getByLabel("Email").fill(`citizen-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByRole("heading", { name: "Hello, Test" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Check a road" }).first().click();
  await page.getByRole("button", { name: "Use an example" }).click();
  await expect(page.getByAltText("Your photo")).toBeVisible();
  await page
    .getByRole("application", { name: "Click to choose the place" })
    .click({ position: { x: 90, y: 120 } });
  await page.getByRole("button", { name: "Find damage" }).click();
  await expect(
    page.getByRole("heading", { name: "What the network sees" }),
  ).toBeVisible();
  await expect(page.getByAltText("Photo with marked damage")).toBeVisible();
  await page.getByRole("link", { name: "Open the hazard" }).click();
  await expect(page.getByText("Reported", { exact: true })).toBeVisible();
  await expect(page.getByText("Upload repair photo")).toBeHidden();

  await page.getByRole("link", { name: "My photos" }).click();
  await expect(page.getByRole("link", { name: /^Road photo/ })).toHaveCount(1);
});

test("an engineer closes a place with a photo of the repaired road", async ({
  page,
}) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("engineer@example.com");
  await page.getByLabel("Password").fill(demoPassword);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Check a road" }).first().click();
  await page.getByRole("button", { name: "Use an example" }).click();
  await expect(page.getByAltText("Your photo")).toBeVisible();
  await page
    .getByRole("application", { name: "Click to choose the place" })
    .click({ position: { x: 220, y: 60 } });
  await page.getByRole("button", { name: "Find damage" }).click();
  await page.getByRole("link", { name: "Open the hazard" }).click();
  await page.getByRole("button", { name: "Plan the repair" }).click();
  await expect(
    page.getByText("Repair planned", { exact: true }).first(),
  ).toBeVisible();

  const upload = page.getByLabel("Upload repair photo");
  await upload.setInputFiles("public/example.jpg");
  await expect(page.getByText("Not accepted.")).toBeVisible();
  await upload.setInputFiles("e2e/repaired.jpg");
  await expect(page.getByText("Repaired, photo checked")).toBeVisible();
  await expect(upload).toBeHidden();
});

test("drive mode finds damage in a video and reports it", async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Test Driver");
  await page.getByLabel("Email").fill(`driver-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/app");
  await page.goto("/app/drive");
  await page.getByRole("button", { name: "Use an example" }).click();
  await expect(page.getByText(/^Track with \d+ points/)).toBeVisible();
  await page.getByLabel("Keep places from").selectOption("8");
  await page.getByRole("button", { name: "Start" }).click();
  // The network runs in this browser and looks at a picture every two seconds
  await expect(page.getByText(/^Damaged places \([2-9]\)$/)).toBeVisible({
    timeout: 60_000,
  });
  await page.getByRole("button", { name: "Stop" }).click();

  // The photos wait on the device until somebody decides
  await page.reload();
  await expect(page.getByText(/^Damaged places \([2-9]\)$/)).toBeVisible();
  await page.getByRole("button", { name: "Delete this photo" }).first().click();
  const report = page.getByRole("button", { name: /^Report all/ });
  const count = Number((await report.innerText()).replace(/\D/g, ""));
  await report.click();
  await expect(page.getByText("Damaged places (0)")).toBeVisible();
  await page.getByRole("link", { name: "Reported photos" }).click();
  await expect(page.getByRole("link", { name: /^Road photo/ })).toHaveCount(
    count,
  );
});
