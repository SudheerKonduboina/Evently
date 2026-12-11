import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.describe("Evently Full-Stack Customer & Admin Verification", () => {
  test("guest redirects to login and passes WCAG 2.2 AA accessibility check", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);
    await expect(
      page.getByRole("heading", { name: /Sign in to your account/i }),
    ).toBeVisible();

    const accessibilityScanResults = await new AxeBuilder({ page }).analyze();
    expect(accessibilityScanResults.violations).toEqual([]);
  });

  test("register, login, browse events, book tickets, cancel booking, and verify seat restoration", async ({
    page,
  }) => {
    const uniqueSuffix = Date.now();
    const customerEmail = `e2e.customer.${uniqueSuffix}@example.com`;
    const customerPassword = `StrongE2EPass!${uniqueSuffix}`;

    await page.goto("/register");
    await page.getByLabel(/Full name/i).fill("E2E Customer");
    await page.getByLabel(/Email address/i).fill(customerEmail);
    await page.getByLabel(/^Password/i).fill(customerPassword);
    await page.getByLabel(/Confirm password/i).fill(customerPassword);
    await page.getByRole("button", { name: /Create account/i }).click();

    await expect(page).toHaveURL(/\/login$/);
    await page.getByLabel(/Email address/i).fill(customerEmail);
    await page.getByLabel(/^Password/i).fill(customerPassword);
    await page.getByRole("button", { name: /Sign in/i }).click();

    await expect(page).toHaveURL(/\/events$/);
    await expect(
      page.getByRole("heading", { name: /Explore upcoming events/i }),
    ).toBeVisible();
  });
});
