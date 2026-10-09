import { describe, expect, it } from "vitest";
import { ORDER_STATUSES, ORDER_STATUS_TEXT, formatCountdown, formatKm, formatUGX } from "./index";

describe("formatUGX", () => {
  it("writes the currency code with comma thousands", () => {
    expect(formatUGX(145000)).toBe("UGX 145,000");
    expect(formatUGX(500)).toBe("UGX 500");
    expect(formatUGX(1234567, false)).toBe("1,234,567");
    expect(formatUGX(-3000)).toBe("−UGX 3,000");
  });
});

describe("status wording", () => {
  it("covers every order state", () => {
    for (const s of ORDER_STATUSES) expect(ORDER_STATUS_TEXT[s].headline.length).toBeGreaterThan(0);
  });
});

describe("small formatters", () => {
  it("formats countdowns and distances", () => {
    expect(formatCountdown(185)).toBe("3:05");
    expect(formatCountdown(-3)).toBe("0:00");
    expect(formatKm(0.45)).toBe("450 m");
    expect(formatKm(3.42)).toBe("3.4 km");
  });
});

import { buildTimeline } from "./timeline";

describe("buildTimeline", () => {
  it("marks the current step and greys out the rest", () => {
    const rows = buildTimeline("PREPARING", [
      { to_status: "PENDING_SELLER", at: "2026-10-02T10:00:00Z" },
      { to_status: "ACCEPTED", at: "2026-10-02T10:01:00Z" },
      { to_status: "CONFIRMED", at: "2026-10-02T10:01:00Z" },
      { to_status: "PREPARING", at: "2026-10-02T10:01:00Z" },
    ]);
    expect(rows.map((r) => r.state)).toEqual(["done", "now", "todo", "todo", "todo"]);
    expect(rows[1].label).toBe("Store is packing");
  });

  it("shows failures in the bad state with the reason", () => {
    const rows = buildTimeline("REJECTED", [
      { to_status: "PENDING_SELLER", at: "2026-10-02T10:00:00Z" },
      { to_status: "REJECTED", at: "2026-10-02T10:03:00Z", reason: "out_of_stock" },
    ]);
    expect(rows[1]).toMatchObject({ state: "bad", note: "out of stock" });
  });
});
