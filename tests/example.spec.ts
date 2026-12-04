import { expect, test } from "@playwright/test";

test("root opens the Mobi501 admin sign-in screen", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveURL(/\/connexion$/);
  await expect(
    page.getByRole("heading", { name: "Ravi de vous retrouver." }),
  ).toBeVisible();
  await expect(page.getByLabel("Adresse e-mail")).toBeVisible();
  await expect(
    page.getByRole("textbox", { name: "Mot de passe" }),
  ).toBeVisible();
});

test("unknown routes render the sign-in screen", async ({ page }) => {
  await page.goto("/route-inconnue", { waitUntil: "domcontentloaded" });

  await expect(
    page.getByRole("heading", { name: "Ravi de vous retrouver." }),
  ).toBeVisible();
});
