import { test as base, expect } from "@playwright/test";

// ids from contracts/fixtures/*.json, which `make api-mock` serves
export const IDS = { circular: "CIRC-1405-07", ruleset: "RS-07-v3", report: "RH-9131", alert: "ALR-0142", incident: "INC-0142" } as const;

/** Fails a test on any uncaught exception in the page: a crash the user would see as a blank or frozen screen. */
export const test = base.extend<{ pageErrors: string[] }>({
  pageErrors: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await use(errors);
      expect(errors, "uncaught errors in the page").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
