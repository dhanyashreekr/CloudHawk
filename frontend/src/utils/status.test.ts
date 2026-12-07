import { afterEach, describe, it, mock } from "node:test";
import assert from "node:assert/strict";
import { formatUptime, riskLevel, timeAgo } from "./status.ts";

describe("riskLevel", () => {
  it("uses the documented cut-offs (30 / 60 / 80)", () => {
    assert.equal(riskLevel(0).label, "Low");
    assert.equal(riskLevel(29.9).label, "Low");
    assert.equal(riskLevel(30).label, "Moderate");
    assert.equal(riskLevel(59.9).label, "Moderate");
    assert.equal(riskLevel(60).label, "High");
    assert.equal(riskLevel(79.9).label, "High");
    assert.equal(riskLevel(80).label, "Critical");
    assert.equal(riskLevel(100).label, "Critical");
  });
  it("colours low risk green and high risk red", () => {
    assert.equal(riskLevel(5).color, "text-ok");
    assert.equal(riskLevel(95).color, "text-crit");
  });
});

describe("timeAgo", () => {
  afterEach(() => mock.timers.reset());
  it("handles null", () => assert.equal(timeAgo(null), "never"));
  it("picks the right unit", () => {
    mock.timers.enable({ apis: ["Date"], now: Date.parse("2026-01-10T12:00:00Z") });
    assert.equal(timeAgo("2026-01-10T11:59:30Z"), "30s ago");
    assert.equal(timeAgo("2026-01-10T11:55:00Z"), "5m ago");
    assert.equal(timeAgo("2026-01-10T09:00:00Z"), "3h ago");
    assert.equal(timeAgo("2026-01-08T12:00:00Z"), "2d ago");
  });
  it("never goes negative for a timestamp slightly in the future", () => {
    mock.timers.enable({ apis: ["Date"], now: Date.parse("2026-01-10T12:00:00Z") });
    assert.equal(timeAgo("2026-01-10T12:00:05Z"), "0s ago");
  });
});

describe("formatUptime", () => {
  it("formats each range", () => {
    assert.equal(formatUptime(45), "45s");
    assert.equal(formatUptime(125), "2m");
    assert.equal(formatUptime(3 * 3600 + 20 * 60), "3h 20m");
    assert.equal(formatUptime(2 * 86400 + 5 * 3600), "2d 5h");
  });
  it("shows a dash for anything that is not a number", () => {
    assert.equal(formatUptime(undefined), "–");
    assert.equal(formatUptime("12"), "–");
  });
});
