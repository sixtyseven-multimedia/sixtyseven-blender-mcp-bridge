// The individual classification of the 289 differences found when the golden publication was refreshed (audit R14).
// It documents that every line was judged and that no unintended drift remained; it does not regenerate anything.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { CONTRACT } from "./data.js";

interface Row { tool: string; surface: string; pointer: string; category: string; verdict: string; commit: string }
interface Review {
  differences: number;
  unintendedDrift: number;
  categories: Record<string, { verdict: string; count: number; reason: string }>;
  rows: Row[];
}
const review = JSON.parse(readFileSync(join(CONTRACT, "drift-review.json"), "utf8")) as Review;

describe("golden drift review", () => {
  it("classified every difference and found no unintended drift", () => {
    expect(review.unintendedDrift).toBe(0);
    expect(review.rows).toHaveLength(review.differences);
    expect(review.rows.every((row) => row.verdict === "intended")).toBe(true);
  });

  it("keeps the per-category counts consistent with the rows", () => {
    for (const [name, info] of Object.entries(review.categories)) {
      expect(info.verdict).toBe("intended");
      expect(info.reason.length).toBeGreaterThan(20);
      expect(review.rows.filter((row) => row.category === name)).toHaveLength(info.count);
    }
    const total = Object.values(review.categories).reduce((sum, info) => sum + info.count, 0);
    expect(total).toBe(review.differences);
  });

  it("does not list a row twice", () => {
    const keys = review.rows.map((row) => `${row.surface}|${row.tool}|${row.pointer}`);
    expect(new Set(keys).size).toBe(keys.length);
  });
});
