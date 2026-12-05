import { describe, expect, it } from "vitest";
import { z } from "zod";
import { inputForRegistration, projectRegisteredInput } from "../../src/tools/input-publication.js";

const step = z.discriminatedUnion("kind", [
  z.strictObject({ kind: z.literal("spin"), spin_steps: z.number().int().min(2).default(8) }),
  z.strictObject({ kind: z.literal("smooth"), factor: z.number().min(0).max(1) })
]);
const source = z.strictObject({ selection: z.strictObject({ steps: z.array(step).min(1) }) });

describe("explicit root object projection", () => {
  it("publishes closed nested objects and leaves defaults to the original parser", () => {
    const projected = projectRegisteredInput(source, "test_tool");
    const shape = z.toJSONSchema(projected, { io: "input" });
    expect(shape).toMatchObject({
      additionalProperties: false,
      properties: {
        selection: {
          additionalProperties: false,
          properties: {
            steps: {
              minItems: 1,
              items: { additionalProperties: false, required: ["kind"] }
            }
          }
        }
      }
    });
    const text = JSON.stringify(shape);
    for (const keyword of ["default", "oneOf", "anyOf", "allOf", "$ref"]) {
      expect(text).not.toContain(JSON.stringify(keyword) + ":");
    }
    const raw = { selection: { steps: [{ kind: "spin" }] } };
    expect(projected.parse(raw)).toEqual(raw);
    expect(source.parse(raw).selection.steps[0]).toEqual({ kind: "spin", spin_steps: 8 });
    expect(inputForRegistration(source, "unregistered")).toBe(source);
  });

  it("reports the nested path for invalid variant arguments", () => {
    const result = projectRegisteredInput(source, "test_tool").safeParse({
      selection: { steps: [{ kind: "spin", factor: 0.4 }] }
    });
    expect(result.error?.issues[0]?.path).toEqual(["selection", "steps", 0]);
  });

  it("refuses open objects and different constraints for the same variant field", () => {
    expect(() => projectRegisteredInput(z.object({ key: z.string() }), "test_tool")).toThrow("test_tool");
    const collision = z.discriminatedUnion("kind", [
      z.strictObject({ kind: z.literal("one"), count: z.number().min(1) }),
      z.strictObject({ kind: z.literal("two"), count: z.number().min(2) })
    ]);
    const input = z.strictObject({ steps: z.array(collision) });
    expect(() => projectRegisteredInput(input, "test_tool")).toThrow("test_tool.steps[].count");
  });
});
