// The contract itself. On the unchanged baseline 6c53265 some of these tests MUST fail;
// contract/baseline-expectation.json states which ones.
import { beforeAll, describe, expect, it } from "vitest";
import { evaluate, type Facts, type Violation } from "./engine.js";
import { collectFacts } from "./facts.js";
import { checkFailClosed, checkPublicZodOnly, checkReferencesNeverWritten } from "./guards.js";

const RULES: Record<string, string> = {
  C0: "tool inventory is complete",
  C1: "every input schema root is a plain object",
  C2: "every published object is closed",
  C3: "published properties match the inventory",
  C4: "published required fields match the inventory",
  C5: "nothing the runtime accepts is refused by the publication",
  C6: "every valid vector reaches the bridge exactly once",
  C7: "invalid input never reaches the bridge; the original schema decides; validation error shape",
  C8: "differences between publication and runtime equal the register",
  C9: "projected schemas publish no default at any depth",
  C10: "published variants match the inventory",
  C11: "publication and runtime schemas equal the golden reference",
  C12: "reference data is complete, unique, isolated and frozen",
  C13: "variant hints are present and correct",
  C14: "every tool publishes an object output schema",
  C15: "input values and wire defaults are unaltered"
};

describe("MCP schema contract", () => {
  let facts: Facts;
  let violations: Violation[];

  beforeAll(async () => {
    facts = await collectFacts();
    violations = evaluate(facts);
  }, 180000);

  it("executed every vector", () => {
    expect(facts.vectors.length).toBeGreaterThan(1000);
    expect(facts.observations.size).toBe(facts.vectors.length);
  });

  for (const [rule, title] of Object.entries(RULES)) {
    it(`${rule} ${title}`, () => {
      const found = violations.filter((v) => v.rule === rule).map((v) => `${v.tool}: ${v.subject}`);
      expect(found.length, found.slice(0, 5).join("\n")).toBe(0);
    });
  }

  it("G1 unsupported constructs stop the server before it listens", async () => {
    const found = (await checkFailClosed()).map((v) => v.subject);
    expect(found.length, found.join("\n")).toBe(0);
  }, 60000);

  it("G2 sources use public Zod interfaces only", () => {
    expect(checkPublicZodOnly()).toEqual([]);
  });

  it("G3 no test, script or workflow writes the reference data", () => {
    expect(checkReferencesNeverWritten()).toEqual([]);
  });
});
