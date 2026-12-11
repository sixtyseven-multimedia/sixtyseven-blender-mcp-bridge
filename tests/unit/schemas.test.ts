import { describe, expect, it } from "vitest";
import {
  createPrimitiveSchema,
  deleteObjectsSchema,
  renderPreviewSchema,
  saveCopySchema,
  setTransformSchema
} from "../../src/bridge/schemas.js";
import { createCurve } from "../../src/bridge/curve-schemas.js";
import { customSweep } from "../../src/bridge/form-schemas.js";
import { loadInventory, loadVectors, type Args } from "../contract/data.js";
import { PREDICATES } from "../contract/rule-predicates.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";

describe("tool schemas", () => {
  it("requires all tool annotations", () => {
    expect(TOOL_DEFINITIONS).toHaveLength(59);
    for (const tool of TOOL_DEFINITIONS) {
      expect(tool.annotations.readOnlyHint).toEqual(expect.any(Boolean));
      expect(tool.annotations.destructiveHint).toEqual(expect.any(Boolean));
      expect(tool.annotations.openWorldHint).toEqual(expect.any(Boolean));
    }
  });

  it("enforces render preview limits", () => {
    expect(renderPreviewSchema.safeParse({ width: 2048, height: 2048 }).success).toBe(true);
    expect(renderPreviewSchema.safeParse({ width: 2048, height: 2049 }).success).toBe(false);
    expect(renderPreviewSchema.safeParse({ width: 1024, height: 1024, samples: 65 }).success).toBe(false);
  });

  it("validates exact delete names", () => {
    expect(deleteObjectsSchema.safeParse({ names: [] }).success).toBe(false);
    expect(deleteObjectsSchema.safeParse({ names: ["Cube", "Cube"] }).success).toBe(false);
    expect(deleteObjectsSchema.safeParse({ names: ["Cube*"] }).success).toBe(true);
    expect(deleteObjectsSchema.safeParse({ names: ["Cube"] }).success).toBe(true);
  });

  it.each([
    ["lone high surrogate", "\ud800"],
    ["128 code points exceeding Blenderâ€™s byte limit", "\u{1f680}".repeat(128)]
  ])("passes the exact name to the bridge for %s", (_label, name) => {
    const payload = { names: ["Cube", name] };
    expect(deleteObjectsSchema.parse(JSON.parse(JSON.stringify(payload)))).toEqual(payload);
  });

  it("rejects path traversal and absolute save paths", () => {
    expect(saveCopySchema.safeParse({ relative_path: "../x.blend" }).success).toBe(false);
    expect(saveCopySchema.safeParse({ relative_path: "/tmp/x.blend" }).success).toBe(false);
    expect(saveCopySchema.safeParse({ relative_path: "renders/x.txt" }).success).toBe(false);
    expect(saveCopySchema.safeParse({ relative_path: "renders/x.blend" }).success).toBe(true);
  });

  it("rejects Windows rooted, UNC and drive save paths but keeps relative ones", () => {
    const rejected = ["\\\\server\\share\\copy.blend", "\\\\?\\UNC\\server\\share\\copy.blend", "\\copy.blend", "/copy.blend", "C:\\copy.blend", "C:/copy.blend", "C:copy.blend", "C:folder\\copy.blend", "c:copy.blend"];
    const accepted = ["copy.blend", "folder\\copy.blend", "folder/copy.blend"];
    const flagged = (relative_path: string) => PREDICATES["R-PATH-RELATIVE"]!.violated({ relative_path }, "save_copy", loadInventory());
    for (const relative_path of rejected) {
      expect(saveCopySchema.safeParse({ relative_path }).success, relative_path).toBe(false);
      expect(flagged(relative_path), relative_path).toBe(true);
    }
    for (const relative_path of accepted) {
      expect(saveCopySchema.safeParse({ relative_path }).success, relative_path).toBe(true);
      expect(flagged(relative_path), relative_path).toBe(false);
    }
  });

  it("treats +0 and -0 as the same coordinate in runtime schemas and rule predicates", () => {
    const cases = [
      {
        rule: "R-CURVE-NO-COINCIDENT",
        tool: "create_curve",
        schema: createCurve,
        build: (a: number[], b: number[]) => ({ name: "A", kind: "poly", points: [{ co: a }, { co: b }] })
      },
      {
        rule: "R-SWEEP-NO-REPEATED-PATH",
        tool: "sweep_custom_profile",
        schema: customSweep,
        build: (a: number[], b: number[]) => ({ name: "A", path: [a, b], profile: [[0, 0], [1, 0], [0, 1]] })
      }
    ];
    for (const { rule, tool, schema, build } of cases) {
      const flagged = (args: Args) => PREDICATES[rule]!.violated(args, tool, loadInventory());
      const duplicate = build([1, 0, 0], [1, -0, 0]);
      expect(schema.safeParse(duplicate).success, rule).toBe(false);
      expect(flagged(duplicate), rule).toBe(true);
      const distinct = build([1, 0, 0], [1, 1, 0]);
      expect(schema.safeParse(distinct).success, rule).toBe(true);
      expect(flagged(distinct), rule).toBe(false);
    }
    // The closing segment of a cyclic curve uses the same comparison.
    const cyclic = { name: "A", kind: "poly", cyclic: true, points: [{ co: [0, 0, 0] }, { co: [1, 0, 0] }, { co: [-0, 0, 0] }] };
    expect(createCurve.safeParse(cyclic).success).toBe(false);
    expect(PREDICATES["R-CURVE-NO-COINCIDENT"]!.violated(cyclic, "create_curve", loadInventory())).toBe(true);
  });

  it("keeps negative zero in the stored reference vectors when loading them", () => {
    const vectors = loadVectors();
    const find = (id: string) => vectors.find((v) => v.id === id)!.args;
    const curve = find("create_curve/rule/R-CURVE-NO-COINCIDENT/signed-zero") as { points: { co: number[] }[] };
    const sweep = find("sweep_custom_profile/rule/R-SWEEP-NO-REPEATED-PATH/signed-zero") as { path: number[][] };
    for (const [first, second] of [[curve.points[0]!.co, curve.points[1]!.co], [sweep.path[0]!, sweep.path[1]!]]) {
      expect(Object.is(first![1], 0)).toBe(true);
      expect(Object.is(second![1], -0)).toBe(true);
    }
  });

  it("rejects missing transform fields and zero scale by default", () => {
    expect(setTransformSchema.safeParse({ name: "Cube" }).success).toBe(false);
    expect(setTransformSchema.safeParse({ name: "Cube", scale: [1, 0, 1] }).success).toBe(false);
    expect(setTransformSchema.safeParse({ name: "Cube", scale: [1, 0, 1], allow_zero_scale: true }).success).toBe(true);
  });

  it("rejects irrelevant primitive-specific settings", () => {
    expect(createPrimitiveSchema.safeParse({ primitive_type: "cube", name: "Cube", vertices: 8 }).success).toBe(false);
    expect(createPrimitiveSchema.safeParse({ primitive_type: "cylinder", name: "Cylinder", vertices: 16 }).success).toBe(true);
  });
});
