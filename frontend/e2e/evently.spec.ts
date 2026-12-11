import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.describe("Part 5 Section 1 — Live Customer Full-Stack Integration", () => {
  test("guest redirects to login and passes WCAG 2.2 AA accessibility check", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);
    await expect(
      page.getByRole("heading", { name: /Sign in to your account/i }),
    ).toBeVisible();

    const loginAxe = await new AxeBuilder({ page }).analyze();
    expect(loginAxe.violations).toEqual([]);
  });

  test("complete customer lifecycle: register, login, search, atomic booking, PDF ticket, cancel, seat restore, and 403 guard", async ({
    page,
  }) => {
    const uniqueSuffix = Date.now();
    const customerEmail = `e2e.customer.${uniqueSuffix}@example.com`;
    const customerPassword = `StrongE2EPass!${uniqueSuffix}`;

    // 1. Register new synthetic customer in PostgreSQL
    await page.goto("/register");
    await page.getByLabel(/Full name/i).fill("E2E Customer");
    await page.getByLabel(/Email address/i).fill(customerEmail);
    await page.getByLabel(/^Password/i).fill(customerPassword);
    await page.getByLabel(/Confirm password/i).fill(customerPassword);
    await page.getByRole("button", { name: /Create account/i }).click();

    // 2. Sign in and reach live Event Discovery
    await expect(page).toHaveURL(/\/login$/);
    await page.getByLabel(/Email address/i).fill(customerEmail);
    await page.getByLabel(/^Password/i).fill(customerPassword);
    await page.getByRole("button", { name: /Sign in/i }).click();

    await expect(page).toHaveURL(/\/events$/);
    await expect(
      page.getByRole("heading", { name: /Explore upcoming events/i }),
    ).toBeVisible();

    // Sold-out seeded event ("The Midnight Stage") must have booking disabled
    await expect(page.getByText("The Midnight Stage")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Sold out$/i })).toBeDisabled();

    // Verify accessibility on live authenticated events page
    const eventsAxe = await new AxeBuilder({ page }).analyze();
    expect(eventsAxe.violations).toEqual([]);

    // 3. Combined search filters through GET /api/events/search
    await page.getByLabel(/Search by event name/i).fill("AI Engineering");
    await expect(page.getByText("AI Engineering Workshop")).toBeVisible();
    await expect(page.getByText("Future Technology Summit")).not.toBeVisible();
    await page.getByRole("button", { name: /Clear all filters/i }).click();
    await expect(page.getByText("Future Technology Summit")).toBeVisible();

    // 4. Open Event Details and book 2 tickets for AI Engineering Workshop (dynamic N -> N-2 seats)
    await page.getByRole("link", { name: "AI Engineering Workshop" }).click();
    await expect(page).toHaveURL(/\/events\/.+$/);
    const seatsBadge = page.getByText(/\d+\s*\/\s*\d+/).first();
    const initialSeatsText = (await seatsBadge.textContent()) ?? "";
    const [availStr = "0", capStr = "0"] = initialSeatsText.split("/").map((s) => s.trim());
    const initialAvail = Number(availStr);
    const totalCap = Number(capStr);
    expect(initialAvail).toBeGreaterThanOrEqual(2);

    await page.getByRole("button", { name: /Book tickets/i }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();

    const qtyInput = dialog.getByLabel(/Number of tickets/i);
    await qtyInput.fill("2");
    await expect(dialog.getByText(/998\.00/)).toBeVisible();
    await dialog.getByRole("button", { name: /Confirm booking/i }).click();

    await expect(dialog.getByText("Reservation completed")).toBeVisible();
    const refText = (await dialog.locator("span.font-mono").first().textContent())?.trim() ?? "";
    expect(refText).toMatch(/^BKG-/);

    // 5. Download genuine PDF ticket binary via live backend endpoint
    const downloadPromise = page.waitForEvent("download");
    await dialog.getByRole("button", { name: /Download PDF ticket/i }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toContain(".pdf");
    const downloadPath = await download.path();
    expect(downloadPath).toBeTruthy();

    // Close/navigate to My Bookings and verify PostgreSQL inventory deduction
    await dialog.getByRole("link", { name: /View My Bookings/i }).click();
    await expect(page).toHaveURL(/\/bookings$/);
    await expect(page.getByText(refText)).toBeVisible();

    const bookingsAxe = await new AxeBuilder({ page }).analyze();
    expect(bookingsAxe.violations).toEqual([]);

    // Verify customer cannot access /admin directly (403 Forbidden, session intact)
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/forbidden$/);
    await expect(page.getByRole("heading", { name: /Access denied/i })).toBeVisible();
    await page.getByRole("link", { name: /Return to your dashboard/i }).click();
    await expect(page).toHaveURL(/\/events$/);

    // Confirm seat count decremented by 2 in PostgreSQL
    await page.getByRole("link", { name: "AI Engineering Workshop" }).click();
    await expect(page.getByText(`${initialAvail - 2} / ${totalCap}`)).toBeVisible();

    // 6. Cancel booking in My Bookings and verify seat restoration back to initialAvail
    await page.getByRole("link", { name: /My Bookings/i }).first().click();
    await expect(page).toHaveURL(/\/bookings$/);
    await page.getByRole("button", { name: /Cancel booking/i }).first().click();
    await page.getByRole("button", { name: /Confirm cancellation/i }).click();

    await expect(page.getByRole("button", { name: /Cancel booking/i })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Download ticket/i })).toHaveCount(0);

    await page.getByRole("link", { name: /Explore Events/i }).first().click();
    await page.getByRole("link", { name: "AI Engineering Workshop" }).click();
    await expect(page.getByText(`${initialAvail} / ${totalCap}`)).toBeVisible();
  });
});
