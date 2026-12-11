import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

function createValidPngBuffer(): Buffer {
  const script = [
    "import io, sys",
    "from PIL import Image",
    "buf = io.BytesIO()",
    "Image.new('RGB', (64, 64), color=(37, 99, 235)).save(buf, format='PNG')",
    "sys.stdout.buffer.write(buf.getvalue())",
  ].join("; ");
  return execFileSync(backendPythonPath(), ["-c", script]);
}

function futureDateTimeLocal(daysAhead: number): string {
  const dt = new Date(Date.now() + daysAhead * 86_400_000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T18:00`;
}

function backendPythonPath(): string {
  const winPython = path.resolve(process.cwd(), "..", "backend", ".venv", "Scripts", "python.exe");
  if (fs.existsSync(winPython)) return winPython;
  return path.resolve(process.cwd(), "..", "backend", ".venv", "bin", "python");
}

function inspectPdfAndSignQr(pdfPath: string, bookingId: string): { text: string; qrToken: string } {
  const backendDir = path.resolve(process.cwd(), "..", "backend");
  const script = [
    "import json, sys",
    "from uuid import UUID",
    "from pypdf import PdfReader",
    "from app.core.config import Settings",
    "from app.infrastructure.qr.signer import HmacTicketSigner",
    "reader = PdfReader(sys.argv[1])",
    "text = '\\n'.join((page.extract_text() or '') for page in reader.pages)",
    "token = HmacTicketSigner(settings=Settings()).sign(UUID(sys.argv[2]))",
    "print(json.dumps({'text': text, 'qrToken': token}))",
  ].join("; ");
  const raw = execFileSync(backendPythonPath(), ["-c", script, pdfPath, bookingId], {
    cwd: backendDir,
    encoding: "utf-8",
  });
  return JSON.parse(raw) as { text: string; qrToken: string };
}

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

    const filtersBtn = page.getByRole("button", { name: /^Filters$/i });
    if (await filtersBtn.isVisible()) {
      await filtersBtn.click();
    }

    // Sold-out seeded event ("The Midnight Stage") must have booking disabled
    await page.getByLabel(/Search by event name/i).fill("Midnight Stage");
    await expect(page.getByText("The Midnight Stage")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Sold out$/i })).toBeDisabled();

    // Verify accessibility on live authenticated events page
    const eventsAxe = await new AxeBuilder({ page }).analyze();
    expect(eventsAxe.violations).toEqual([]);

    // 3. Combined search filters through GET /api/events/search + URL persistence across reload
    await page.getByRole("button", { name: /Clear all filters/i }).click();
    await page.getByLabel(/Search by event name/i).fill("AI Engineering");
    await expect(page.getByText("AI Engineering Workshop")).toBeVisible();
    await expect(page.getByText("Future Technology Summit")).not.toBeVisible();
    await page.getByRole("button", { name: /Clear all filters/i }).click();
    await expect(page.getByText("Future Technology Summit")).toBeVisible();

    await page.getByLabel(/Search by venue/i).fill("Hyderabad");
    await page.getByLabel(/^Category$/i).selectOption("conference");
    await page.getByLabel(/Min price/i).fill("1000");
    await page.getByLabel(/Max price/i).fill("2000");
    await page.getByLabel(/Sort by/i).selectOption("ticket_price:asc");
    await expect(page).toHaveURL(/venue=Hyderabad/);
    await expect(page).toHaveURL(/category=conference/);
    await expect(page.getByText("Future Technology Summit")).toBeVisible();
    await expect(page.getByText("AI Engineering Workshop")).not.toBeVisible();

    await page.reload();
    await expect(page.getByText("Future Technology Summit")).toBeVisible();
    await expect(page.getByText("AI Engineering Workshop")).not.toBeVisible();
    if (await filtersBtn.isVisible()) {
      await filtersBtn.click();
    }
    await page.getByRole("button", { name: /Clear all filters/i }).click();
    await expect(page.getByText("AI Engineering Workshop")).toBeVisible();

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

    const openMobileNavIfPresent = async () => {
      const toggle = page.getByRole("button", { name: /Open navigation menu/i });
      if (await toggle.isVisible()) {
        await toggle.click();
      }
    };

    // 6. Cancel booking in My Bookings and verify seat restoration back to initialAvail
    await openMobileNavIfPresent();
    await page.getByRole("link", { name: /My Bookings/i }).first().click();
    await expect(page).toHaveURL(/\/bookings$/);

    // Responsive check + verify JWT is never stored in Web Storage
    const storageCheck = await page.evaluate(() => ({
      noLocal: window.localStorage.length === 0,
      noSession: window.sessionStorage.length === 0,
      fitsViewport: document.documentElement.scrollWidth <= window.innerWidth + 1,
    }));
    expect(storageCheck.noLocal).toBe(true);
    expect(storageCheck.noSession).toBe(true);
    expect(storageCheck.fitsViewport).toBe(true);

    await page.getByRole("button", { name: /Cancel booking/i }).first().click();
    await page.getByRole("button", { name: /Confirm cancellation/i }).click();

    await expect(page.getByRole("button", { name: /Cancel booking/i })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Download ticket/i })).toHaveCount(0);

    await openMobileNavIfPresent();
    await page.getByRole("link", { name: /Explore Events/i }).first().click();
    await page.getByRole("link", { name: "AI Engineering Workshop" }).click();
    await expect(page.getByText(`${initialAvail} / ${totalCap}`)).toBeVisible();

    // 7. Sign out clears session and subsequent protected route access redirects to /login
    await openMobileNavIfPresent();
    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto("/bookings");
    await expect(page).toHaveURL(/\/login(\?returnTo=%2Fbookings)?$/);
  });
});

test.describe("Part 5 Sections 1–2 — Live Admin, Media, Inventory, QR & Auth Isolation", () => {
  test("admin manages events/media/seats/price/QR while enforcing registration role injection guard, direct RBAC API refusal, and cross-account isolation", async ({
    browser,
  }) => {
    test.setTimeout(75_000);
    const adminEmail = process.env.E2E_ADMIN_EMAIL;
    const adminPassword = process.env.E2E_ADMIN_PASSWORD;
    test.skip(
      !adminEmail || !adminPassword,
      "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run live admin full-stack E2E.",
    );

    const suffix = Date.now();
    const primaryCode = `E2E-${suffix}`;
    const primaryName = `Integration Summit ${suffix}`;
    const disposableCode = `DISP-${suffix}`;
    const disposableName = `Disposable Workshop ${suffix}`;
    const customerEmail = `e2e.lifecycle.${suffix}@example.com`;
    const customerPassword = `StrongLifecycle!${suffix}`;
    const eventLocalDt = futureDateTimeLocal(1);

    const adminContext = await browser.newContext();
    const customerContext = await browser.newContext();
    const customerBContext = await browser.newContext();
    const adminPage = await adminContext.newPage();
    const customerPage = await customerContext.newPage();
    const customerBPage = await customerBContext.newPage();

    try {
      // 1. Admin signs in and reaches /admin dashboard
      await adminPage.goto("/login");
      await adminPage.getByLabel(/Email address/i).fill(adminEmail!);
      await adminPage.getByLabel(/^Password/i).fill(adminPassword!);
      await adminPage.getByRole("button", { name: /Sign in/i }).click();
      await expect(adminPage).toHaveURL(/\/admin$/);
      await expect(adminPage.getByRole("heading", { level: 1 })).toBeVisible();

      const adminAxe = await new AxeBuilder({ page: adminPage }).analyze();
      expect(adminAxe.violations).toEqual([]);

      // 2. Create primary event with genuine PNG multipart image upload
      await adminPage.getByRole("link", { name: "Manage Events", exact: true }).click();
      await expect(adminPage).toHaveURL(/\/admin\/events$/);
      await adminPage.getByRole("link", { name: /Create event/i }).first().click();
      await expect(adminPage).toHaveURL(/\/admin\/events\/new$/);

      await adminPage.locator('input[type="file"]').setInputFiles({
        name: "summit-cover.png",
        mimeType: "image/png",
        buffer: createValidPngBuffer(),
      });
      await expect(adminPage.getByAltText("Event cover preview")).toBeVisible();

      await adminPage.getByLabel(/Event code/i).fill(primaryCode);
      await adminPage.getByLabel(/Category/i).selectOption("conference");
      await adminPage.getByLabel(/Event name/i).fill(primaryName);
      await adminPage.getByLabel(/Venue/i).fill("Bengaluru Exhibition Centre");
      await adminPage.getByLabel(/Date & time/i).fill(eventLocalDt);
      await adminPage.getByLabel(/Ticket price/i).fill("1000");
      await adminPage.getByLabel(/Initial seats/i).fill("100");
      await adminPage.getByRole("button", { name: /^Create event$/i }).click();
      await expect(adminPage).toHaveURL(/\/admin\/events$/);

      // 3. Reject duplicate event_code in PostgreSQL via API & form error banner
      await adminPage.getByRole("link", { name: /Create event/i }).first().click();
      await adminPage.getByLabel(/Event code/i).fill(primaryCode);
      await adminPage.getByLabel(/Event name/i).fill("Duplicate Attempt Event");
      await adminPage.getByLabel(/Venue/i).fill("Duplicate Hall");
      await adminPage.getByLabel(/Date & time/i).fill(eventLocalDt);
      await adminPage.getByLabel(/Ticket price/i).fill("500");
      await adminPage.getByLabel(/Initial seats/i).fill("10");
      await adminPage.getByRole("button", { name: /^Create event$/i }).click();
      await expect(adminPage.getByText(/already exists/i)).toBeVisible();
      await expect(adminPage).toHaveURL(/\/admin\/events\/new$/);

      // 4. Create disposable event (zero bookings) to verify eligible soft delete later
      await adminPage.getByLabel(/Event code/i).fill(disposableCode);
      await adminPage.getByLabel(/Event name/i).fill(disposableName);
      await adminPage.getByRole("button", { name: /^Create event$/i }).click();
      await expect(adminPage).toHaveURL(/\/admin\/events$/);

      // 5. Add 20 seats to primary event (100 -> 120)
      await adminPage.getByLabel(/Filter loaded events/i).fill(primaryCode);
      const primaryRow = adminPage.locator("tbody tr").filter({ hasText: primaryCode });
      await expect(primaryRow).toBeVisible();
      await primaryRow.getByRole("button", { name: /Add seats/i }).click();
      const seatsDialog = adminPage.getByRole("dialog");
      await seatsDialog.getByLabel(/Additional seats/i).fill("20");
      await seatsDialog.getByRole("button", { name: /Confirm add seats/i }).click();
      await expect(primaryRow.getByText("120 / 120")).toBeVisible();

      // 6. Customer registers, sees uploaded event cover image, and books 3 tickets at INR 1,000
      await customerPage.goto("/register");
      await customerPage.getByLabel(/Full name/i).fill("Lifecycle Customer");
      await customerPage.getByLabel(/Email address/i).fill(customerEmail);
      await customerPage.getByLabel(/^Password/i).fill(customerPassword);
      await customerPage.getByLabel(/Confirm password/i).fill(customerPassword);
      await customerPage.getByRole("button", { name: /Create account/i }).click();

      await expect(customerPage).toHaveURL(/\/login$/);
      await customerPage.getByLabel(/Email address/i).fill(customerEmail);
      await customerPage.getByLabel(/^Password/i).fill(customerPassword);
      await customerPage.getByRole("button", { name: /Sign in/i }).click();
      await expect(customerPage).toHaveURL(/\/events$/);

      await customerPage.getByLabel(/Search by event name/i).fill(primaryName);
      const customerImg = customerPage.getByAltText(primaryName).first();
      await expect(customerImg).toBeVisible();
      const loadedWidth = await customerImg.evaluate(
        (img) => (img as HTMLImageElement).naturalWidth,
      );
      expect(loadedWidth).toBeGreaterThan(0);

      await customerPage.getByRole("link", { name: primaryName }).click();
      await expect(customerPage.getByText("120 / 120")).toBeVisible();
      await customerPage.getByRole("button", { name: /Book tickets/i }).click();

      const bookDialog = customerPage.getByRole("dialog");
      await bookDialog.getByLabel(/Number of tickets/i).fill("3");
      await expect(bookDialog.getByText(/3,000\.00/)).toBeVisible();
      await bookDialog.getByRole("button", { name: /Confirm booking/i }).click();
      await expect(bookDialog.getByText("Reservation completed")).toBeVisible();
      const bookingRef =
        (await bookDialog.locator("span.font-mono").first().textContent())?.trim() ?? "";

      await bookDialog.getByRole("link", { name: /View My Bookings/i }).click();
      await customerPage.getByRole("link", { name: primaryName }).first().click();
      await expect(customerPage).toHaveURL(/\/bookings\/.+$/);
      const bookingId = customerPage.url().split("/").pop() ?? "";

      // Inspect real PDF binary with pypdf and obtain valid signed QR verification token
      const downloadPromise = customerPage.waitForEvent("download");
      await customerPage.getByRole("button", { name: /Download PDF ticket/i }).click();
      const download = await downloadPromise;
      const pdfFilePath = await download.path();
      expect(pdfFilePath).toBeTruthy();
      const { text: pdfText, qrToken } = inspectPdfAndSignQr(pdfFilePath!, bookingId);
      expect(pdfText).toContain(bookingRef);
      expect(pdfText).toContain(primaryName);

      // 7. Admin increases event price (1000 -> 1500), confirms active booking blocks delete (409), deletes disposable event
      await adminPage.getByLabel(/Filter loaded events/i).fill(primaryCode);
      await primaryRow.getByRole("link", { name: /^Edit$/i }).click();
      await expect(adminPage.getByRole("heading", { name: /Edit Event/i })).toBeVisible();
      await adminPage.getByLabel(/Ticket price/i).fill("1500");
      await adminPage.getByRole("button", { name: /Save changes/i }).click();
      await expect(adminPage).toHaveURL(/\/admin\/events$/);

      await adminPage.getByLabel(/Filter loaded events/i).fill(primaryCode);
      await primaryRow.getByRole("button", { name: /^Delete$/i }).click();
      await adminPage.getByRole("button", { name: /Confirm delete/i }).click();
      await expect(
        adminPage.getByRole("dialog").getByText(/cannot be deleted while confirmed bookings exist/i),
      ).toBeVisible();
      await adminPage.getByRole("dialog").getByRole("button", { name: /Cancel/i }).click();

      await adminPage.getByLabel(/Filter loaded events/i).fill(disposableCode);
      const disposableRow = adminPage.locator("tbody tr").filter({ hasText: disposableCode });
      await disposableRow.getByRole("button", { name: /^Delete$/i }).click();
      await adminPage.getByRole("button", { name: /Confirm delete/i }).click();
      await expect(disposableRow).toHaveCount(0);

      // 8. Admin QR Verification (reject tampered token, accept live confirmed token)
      await adminPage.getByRole("link", { name: /Verify QR Tickets/i }).first().click();
      await expect(adminPage).toHaveURL(/\/admin\/verify$/);

      await adminPage.getByLabel(/QR ticket token/i).fill("v1.00000000-0000-0000-0000-000000000000.tampered");
      await adminPage.getByRole("button", { name: /Verify ticket/i }).click();
      await expect(adminPage.getByText("Ticket verification failed")).toBeVisible();

      await adminPage.getByLabel(/QR ticket token/i).fill(qrToken);
      await adminPage.getByRole("button", { name: /Verify ticket/i }).click();
      await expect(adminPage.getByText("Valid ticket")).toBeVisible();
      await expect(adminPage.getByText(bookingRef)).toBeVisible();

      // Clear result and verify direct ?token= deep link from scanned QR code URL
      await adminPage.getByRole("button", { name: /Clear/i }).click();
      await adminPage.goto(`/admin/verify?token=${encodeURIComponent(qrToken)}`);
      await expect(adminPage.getByText("Valid ticket")).toBeVisible();
      await expect(adminPage.getByText(bookingRef)).toBeVisible();

      // 8b. Part 5 Section 2 — Role-injection rejection & cross-account isolation
      const roleInjectRes = await customerBPage.request.post("http://127.0.0.1:8000/api/auth/register", {
        data: {
          name: "Privilege Escalator",
          email: `e2e.escalate.${suffix}@example.com`,
          password: `StrongEscalatePass!${suffix}`,
          role: "admin",
        },
      });
      expect(roleInjectRes.status()).toBe(422);

      const customerBEmail = `e2e.customerb.${suffix}@example.com`;
      const customerBPass = `StrongCustomerB!${suffix}`;
      await customerBPage.goto("/register");
      await customerBPage.getByLabel(/Full name/i).fill("Customer Beta");
      await customerBPage.getByLabel(/Email address/i).fill(customerBEmail);
      await customerBPage.getByLabel(/^Password/i).fill(customerBPass);
      await customerBPage.getByLabel(/Confirm password/i).fill(customerBPass);
      await customerBPage.getByRole("button", { name: /Create account/i }).click();

      await expect(customerBPage).toHaveURL(/\/login$/);
      const loginRespPromise = customerBPage.waitForResponse(
        (res) => res.url().endsWith("/api/auth/login") && res.request().method() === "POST",
      );
      await customerBPage.getByLabel(/Email address/i).fill(customerBEmail);
      await customerBPage.getByLabel(/^Password/i).fill(customerBPass);
      await customerBPage.getByRole("button", { name: /Sign in/i }).click();
      const loginResp = await loginRespPromise;
      const loginBody = (await loginResp.json()) as { data: { access_token: string } };
      const customerBToken = loginBody.data.access_token;

      await customerBPage.goto("/bookings");
      await expect(customerBPage.getByText("No bookings yet")).toBeVisible();
      await expect(customerBPage.getByText(bookingRef)).toHaveCount(0);

      await customerBPage.goto(`/bookings/${bookingId}`);
      await expect(customerBPage.getByText("Booking unavailable")).toBeVisible();

      // Direct API IDOR & RBAC checks using Customer B's live JWT against backend
      const hijackCancel = await customerBPage.request.post(
        `http://127.0.0.1:8000/api/bookings/${bookingId}/cancel`,
        { headers: { Authorization: `Bearer ${customerBToken}` } },
      );
      expect(hijackCancel.status()).toBe(404);

      const hijackPdf = await customerBPage.request.get(
        `http://127.0.0.1:8000/api/bookings/${bookingId}/ticket`,
        { headers: { Authorization: `Bearer ${customerBToken}` } },
      );
      expect(hijackPdf.status()).toBe(404);

      const illegalEventCreate = await customerBPage.request.post("http://127.0.0.1:8000/api/events", {
        headers: { Authorization: `Bearer ${customerBToken}` },
        data: {
          event_code: `ILLEGAL-${suffix}`,
          name: "Forbidden Event",
          venue: "None",
          category: "conference",
          event_datetime: "2027-06-01T10:00:00Z",
          ticket_price: "500.00",
          seats_available: 10,
        },
      });
      expect(illegalEventCreate.status()).toBe(403);

      // 9. Customer booking still shows historical INR 3,000.00 after price bump, then cancels
      await customerPage.goto("/bookings");
      await expect(customerPage.getByText(/3,000\.00/)).toBeVisible();
      await customerPage.getByRole("button", { name: /Cancel booking/i }).first().click();
      await customerPage.getByRole("button", { name: /Confirm cancellation/i }).click();
      await expect(customerPage.getByRole("button", { name: /Cancel booking/i })).toHaveCount(0);

      // 10. Previously valid QR token is rejected immediately after booking cancellation
      await adminPage.getByRole("button", { name: /Verify ticket/i }).click();
      await expect(adminPage.getByText("Ticket verification failed")).toBeVisible();

      // 11. Full-stack Sold-Out -> Add Seats recovery (#114) and clean teardown
      const soldOutCode = `SOLD-${suffix}`;
      const soldOutName = `Limited Seats ${suffix}`;
      await adminPage.getByRole("link", { name: "Manage Events", exact: true }).click();
      await adminPage.getByRole("link", { name: /Create event/i }).first().click();
      await adminPage.getByLabel(/Event code/i).fill(soldOutCode);
      await adminPage.getByLabel(/Category/i).selectOption("workshop");
      await adminPage.getByLabel(/Event name/i).fill(soldOutName);
      await adminPage.getByLabel(/Venue/i).fill("Recovery Studio");
      await adminPage.getByLabel(/Date & time/i).fill(eventLocalDt);
      await adminPage.getByLabel(/Ticket price/i).fill("600");
      await adminPage.getByLabel(/Initial seats/i).fill("2");
      await adminPage.getByRole("button", { name: /^Create event$/i }).click();
      await expect(adminPage).toHaveURL(/\/admin\/events$/);

      await customerPage.goto("/events");
      await customerPage.getByLabel(/Search by event name/i).fill(soldOutName);
      await customerPage.getByRole("link", { name: soldOutName }).click();
      await expect(customerPage.getByText("2 / 2")).toBeVisible();
      await customerPage.getByRole("button", { name: /Book tickets/i }).click();
      const soldBookDialog = customerPage.getByRole("dialog");
      await soldBookDialog.getByLabel(/Number of tickets/i).fill("2");
      await soldBookDialog.getByRole("button", { name: /^Confirm booking$/i }).click();
      await expect(soldBookDialog.getByText("Reservation completed")).toBeVisible();
      await soldBookDialog.getByRole("button", { name: /Close dialog/i }).click();

      await expect(customerPage.getByText("0 / 2")).toBeVisible();
      await expect(customerPage.getByText(/This event is currently sold out\./i)).toBeVisible();
      await expect(
        customerPage.getByRole("button", { name: /^Booking unavailable$/i }),
      ).toBeDisabled();

      await customerPage.getByRole("link", { name: /Explore Events/i }).first().click();
      await customerPage.getByLabel(/Search by event name/i).fill(soldOutName);
      await expect(customerPage.getByText(/Showing 1 of 1 upcoming event/i)).toBeVisible();
      await expect(customerPage.getByRole("button", { name: /^Sold out$/i })).toBeDisabled();

      // Admin adds 3 seats -> customer refreshes and can book again (0 -> 3/5 -> 2/5)
      await adminPage.getByLabel(/Filter loaded events/i).fill(soldOutCode);
      const soldOutRow = adminPage.locator("tbody tr").filter({ hasText: soldOutCode });
      await soldOutRow.getByRole("button", { name: /Add seats/i }).click();
      const recoveryDialog = adminPage.getByRole("dialog");
      await recoveryDialog.getByLabel(/Additional seats/i).fill("3");
      await recoveryDialog.getByRole("button", { name: /Confirm add seats/i }).click();
      await expect(soldOutRow.getByText("3 / 5")).toBeVisible();

      await customerPage.getByRole("link", { name: soldOutName }).click();
      await expect(customerPage.getByText("3 / 5")).toBeVisible();
      await customerPage.getByRole("button", { name: /Book tickets/i }).click();
      const rebookDialog = customerPage.getByRole("dialog");
      await rebookDialog.getByLabel(/Number of tickets/i).fill("1");
      await rebookDialog.getByRole("button", { name: /Confirm booking/i }).click();
      await expect(rebookDialog.getByText("Reservation completed")).toBeVisible();
      await rebookDialog.getByRole("link", { name: /View My Bookings/i }).click();

      // Cancel both bookings on soldOutName so admin deletes both temporary E2E events cleanly
      for (let i = 0; i < 2; i += 1) {
        await customerPage.getByRole("button", { name: /Cancel booking/i }).first().click();
        await customerPage.getByRole("button", { name: /Confirm cancellation/i }).click();
      }
      await expect(customerPage.getByRole("button", { name: /Cancel booking/i })).toHaveCount(0);

      await adminPage.getByLabel(/Filter loaded events/i).fill(soldOutCode);
      await soldOutRow.getByRole("button", { name: /^Delete$/i }).click();
      await adminPage.getByRole("button", { name: /Confirm delete/i }).click();
      await expect(soldOutRow).toHaveCount(0);

      await adminPage.getByLabel(/Filter loaded events/i).fill(primaryCode);
      await primaryRow.getByRole("button", { name: /^Delete$/i }).click();
      await adminPage.getByRole("button", { name: /Confirm delete/i }).click();
      await expect(primaryRow).toHaveCount(0);
    } finally {
      await adminContext.close();
      await customerContext.close();
      await customerBContext.close();
    }
  });
});

test.describe("Part 6 Section 7 — Multi-Context Concurrency & Network Fault Recovery", () => {
  test("CONCURRENT-E2E-001 & CANCEL-E2E-006: simultaneous 5-seat booking race and admin non-owner denial", async ({
    browser,
    request,
  }) => {
    const adminEmail = process.env.E2E_ADMIN_EMAIL;
    const adminPassword = process.env.E2E_ADMIN_PASSWORD;
    test.skip(
      !adminEmail || !adminPassword,
      "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run live concurrency acceptance.",
    );

    const apiBase = "http://127.0.0.1:8000/api";
    const suffix = Date.now();
    const custAEmail = `e2e.conca.${suffix}@example.com`;
    const custBEmail = `e2e.concb.${suffix}@example.com`;
    const pw = `StrongRacePass!${suffix}`;

    const adminLogin = await request.post(`${apiBase}/auth/login`, {
      data: { email: adminEmail, password: adminPassword },
    });
    expect(adminLogin.status()).toBe(200);
    const adminToken = (await adminLogin.json()).data.access_token as string;

    for (const email of [custAEmail, custBEmail]) {
      const reg = await request.post(`${apiBase}/auth/register`, {
        data: { name: "Race Customer", email, password: pw },
      });
      expect(reg.status()).toBe(201);
    }

    const evtRes = await request.post(`${apiBase}/events`, {
      headers: { Authorization: `Bearer ${adminToken}` },
      data: {
        event_code: `CONCE2E-${suffix}`,
        name: `Race Event ${suffix}`,
        venue: "Race Hall",
        category: "conference",
        event_datetime: "2027-08-15T12:00:00Z",
        ticket_price: "500.00",
        seats_available: 5,
      },
    });
    expect(evtRes.status()).toBe(201);
    const eventId = (await evtRes.json()).data.id as string;

    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    try {
      const loginA = await ctxA.request.post(`${apiBase}/auth/login`, {
        data: { email: custAEmail, password: pw },
      });
      const loginB = await ctxB.request.post(`${apiBase}/auth/login`, {
        data: { email: custBEmail, password: pw },
      });
      const tokenA = (await loginA.json()).data.access_token as string;
      const tokenB = (await loginB.json()).data.access_token as string;

      // Simultaneous 4-ticket requests against 5 available seats
      const [resA, resB] = await Promise.all([
        ctxA.request.post(`${apiBase}/events/${eventId}/book`, {
          headers: { Authorization: `Bearer ${tokenA}` },
          data: { tickets: 4 },
        }),
        ctxB.request.post(`${apiBase}/events/${eventId}/book`, {
          headers: { Authorization: `Bearer ${tokenB}` },
          data: { tickets: 4 },
        }),
      ]);

      const statuses = [resA.status(), resB.status()].sort((a, b) => a - b);
      expect(statuses).toEqual([201, 409]);

      const winnerToken = resA.status() === 201 ? tokenA : tokenB;
      const winnerPayload = resA.status() === 201 ? await resA.json() : await resB.json();
      const winningBookingId = winnerPayload.data.id as string;

      const evCheck = await request.get(`${apiBase}/events/${eventId}`, {
        headers: { Authorization: `Bearer ${adminToken}` },
      });
      expect((await evCheck.json()).data.seats_available).toBe(1);

      // CANCEL-E2E-006: Admin cannot cancel another customer's booking
      const adminCancelAttempt = await request.post(`${apiBase}/bookings/${winningBookingId}/cancel`, {
        headers: { Authorization: `Bearer ${adminToken}` },
      });
      expect(adminCancelAttempt.status()).toBe(404);

      // Clean owner cancellation & event soft-delete teardown
      expect(
        (
          await request.post(`${apiBase}/bookings/${winningBookingId}/cancel`, {
            headers: { Authorization: `Bearer ${winnerToken}` },
          })
        ).status(),
      ).toBe(200);
      expect(
        (
          await request.delete(`${apiBase}/events/${eventId}`, {
            headers: { Authorization: `Bearer ${adminToken}` },
          })
        ).status(),
      ).toBe(204);
    } finally {
      await ctxA.close();
      await ctxB.close();
    }
  });

  test("RELIABILITY-E2E-001/006 (Fault Injection): event list recovery and lost post-commit booking response", async ({
    page,
    request,
  }) => {
    const adminEmail = process.env.E2E_ADMIN_EMAIL;
    const adminPassword = process.env.E2E_ADMIN_PASSWORD;
    test.skip(
      !adminEmail || !adminPassword,
      "Set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run fault-injection acceptance.",
    );

    const apiBase = "http://127.0.0.1:8000/api";
    const suffix = Date.now();
    const custEmail = `e2e.fault.${suffix}@example.com`;
    const pw = `StrongFaultPass!${suffix}`;

    const adminToken = (
      await (
        await request.post(`${apiBase}/auth/login`, {
          data: { email: adminEmail, password: adminPassword },
        })
      ).json()
    ).data.access_token as string;

    await request.post(`${apiBase}/auth/register`, {
      data: { name: "Fault Customer", email: custEmail, password: pw },
    });

    const eventName = `Fault Recovery Summit ${suffix}`;
    const eventId = (
      await (
        await request.post(`${apiBase}/events`, {
          headers: { Authorization: `Bearer ${adminToken}` },
          data: {
            event_code: `FLT-${suffix}`,
            name: eventName,
            venue: "Fault Lab",
            category: "technology",
            event_datetime: "2027-08-20T12:00:00Z",
            ticket_price: "700.00",
            seats_available: 10,
          },
        })
      ).json()
    ).data.id as string;

    try {
      // 1. Abort initial GET /api/events once -> verify ErrorState + Try again recovery
      let failInitialEvents = true;
      await page.route("**/api/events?*", async (route) => {
        if (failInitialEvents) {
          failInitialEvents = false;
          await route.abort("failed");
          return;
        }
        await route.continue();
      });

      await page.goto("/login");
      await page.getByLabel(/Email address/i).fill(custEmail);
      await page.getByLabel(/^Password/i).fill(pw);
      await page.getByRole("button", { name: /Sign in/i }).click();

      await expect(page.getByText(/Could not load upcoming events/i)).toBeVisible();
      await page.getByRole("button", { name: /Try again/i }).click();
      await expect(page.getByText(eventName)).toBeVisible();
      await page.unroute("**/api/events?*");

      // 2. Drop response AFTER real FastAPI+PostgreSQL commit completes (fault injection)
      await page.getByRole("link", { name: eventName }).click();
      await expect(page).toHaveURL(new RegExp(`/events/${eventId}$`));
      await page.getByRole("button", { name: /Book tickets/i }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByLabel(/Number of tickets/i).fill("2");

      await page.route(`**/api/events/${eventId}/book`, async (route) => {
        await route.fetch();
        await route.abort("failed");
      });

      await dialog.getByRole("button", { name: /Confirm booking/i }).click();
      await expect(dialog.getByRole("link", { name: /Open My Bookings/i })).toBeVisible();
      await page.unroute(`**/api/events/${eventId}/book`);

      await dialog.getByRole("link", { name: /Open My Bookings/i }).click();
      await expect(page).toHaveURL(/\/bookings$/);
      await expect(page.getByText(eventName)).toBeVisible();

      // Clean up committed booking
      await page.getByRole("button", { name: /Cancel booking/i }).first().click();
      await page.getByRole("button", { name: /Confirm cancellation/i }).click();
      await expect(page.getByRole("button", { name: /Cancel booking/i })).toHaveCount(0);
    } finally {
      await request.delete(`${apiBase}/events/${eventId}`, {
        headers: { Authorization: `Bearer ${adminToken}` },
      });
    }
  });
});
