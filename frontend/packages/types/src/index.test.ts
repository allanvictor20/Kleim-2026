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
