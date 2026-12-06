// Proves that the contract is satisfiable and that its checks are not vacuous, BEFORE the projection exists.
// Uses a hand-written reference publication for the projected tools; it is not produced by projection code.
import { beforeAll, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { classifyDiff } from "./classify.js";
import { expand, hashReferenceFiles, loadReferencePublication, loadSelftest, type Vector } from "./data.js";
import { evaluate, lines, parseHint, summarise, walkSchema, type Facts } from "./engine.js";
import { PREDICATES } from "./rule-predicates.js";
import { collectFacts } from "./facts.js";
import { checkFailClosed, probeName, SUPPORTED, UNSUPPORTED, unsupportedProbes, WRITE_APIS, zodInternalUses, type StartServer } from "./guards.js";
import { startStdioServer } from "../../src/stdio-server.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import { judge, REPORT_PREFIX, type Report } from "./oracle.js";

// Every case re-evaluates all rules over the full vector set, including the multi-megabyte boundary vectors of the raised
// mesh limits. That is about 5 s of CPU per case alone and more under parallel load, so the default 10 s is too tight.
vi.setConfig({ testTimeout: 120000 });

type Node = Record<string, unknown> & { properties: Record<string, Node>; required: string[]; enum: string[]; items: Node };

let facts: Facts;
/** Baseline facts with the reference publication and an ideal pass-through projection substituted. */
let reference: Facts;

beforeAll(async () => {
  facts = await collectFacts();
  const publication = loadReferencePublication();
  const tools = facts.tools.map((t) => {
    const schema = publication[t.name.replace("blender_", "")];
    return schema ? { ...t, inputSchema: { ...schema } } : t;
  });
  reference = {
    ...facts,
    tools,
    golden: { ...facts.golden, tools: JSON.parse(JSON.stringify(tools)) as Facts["tools"] },
    projectionOutputs: new Map(
      facts.vectors.filter((v) => v.expect === "accept" && facts.inventory.projectedTools.includes(v.tool)).map((v) => [v.id, v.args])
    )
  };
}, 180000);

const without = <T extends object>(value: T, key: string): T => Object.fromEntries(Object.entries(value).filter(([k]) => k !== key)) as T;

/** Full violation lines of the most recent mutated() call. */
let lastLines: string[] = [];

/** Applies a change to a private copy of the reference facts. */
const mutated = (change: (copy: Facts, schema: (tool: string) => Node) => void): string[] => {
  const copy: Facts = {
    ...reference,
    tools: structuredClone(reference.tools),
    golden: reference.golden,
    vectors: [...reference.vectors],
    gaps: [...reference.gaps],
    limits: [...reference.limits],
    rules: [...reference.rules],
    inventory: structuredClone(reference.inventory),
    observations: new Map(reference.observations),
    originalVerdicts: new Map(reference.originalVerdicts),
    originalIssues: new Map(reference.originalIssues),
    projectionOutputs: new Map(reference.projectionOutputs),
    requiredProbes: new Map(reference.requiredProbes),
    manifest: structuredClone(reference.manifest),
    fileHashes: { ...reference.fileHashes }
  };
  change(copy, (tool) => copy.tools.find((t) => t.name === `blender_${tool}`)!.inputSchema as unknown as Node);
  const violations = evaluate(copy);
  lastLines = lines(violations);
  return summarise(violations);
};

const vector = (id: string): Vector => reference.vectors.find((v) => v.id === id)!;
/** Pretend the runtime verdict for one vector flipped (consistently in transport and original schema). */
const flip = (copy: Facts, id: string, reached: boolean) => {
  const v = vector(id);
  copy.observations.set(id, {
    reached, requestCount: reached ? 1 : 0, operation: reached ? v.tool : undefined, wire: reached ? v.wire : undefined,
    isError: !reached, hasStructuredContent: false, text: reached ? "" : "MCP error -32602: x"
  });
  copy.originalVerdicts.set(id, reached);
  // As in a real run: the original schema reports issues exactly when it rejects.
  if (reached) copy.originalIssues.delete(id);
};

describe("contract is satisfiable and non-vacuous", () => {
  it("the reference publication satisfies every rule", () => {
    expect(summarise(evaluate(reference))).toEqual([]);
  });

  const PRIMARY: Record<string, string> = {
    "C0 tool disappears": "C0 get_status | tool missing",
    "C1 root combinator": "C1 edit_mesh | forbidden keyword in projected schema: anyOf at /",
    "C2 opened object": "C2 create_light | open object at '': additionalProperties=<absent>",
    "C2 opened nested object": "C2 edit_mesh | open object at '.selection': additionalProperties=<absent>",
    "C3 property lost": "C3 add_modifier | properties differ at '': missing=[\"mirror_object_name\"] unexpected=[]",
    "C4 required dropped": "C4 rename_object | required differs at '': missing=[\"new_name\"] unexpected=[]",
    "C4 false required": "C4 get_scene_summary | required differs at '': missing=[] unexpected=[\"max_objects\"]",
    "C5 bound tightened": "C5 render_preview | refused by publication: render_preview/limit/render_preview.samples.maximum/at: data/samples must be <= 63",
    "C6 valid refused": "C6 boolean | boolean/positive/min: requests=0 operation=none",
    "C7 invalid reaches bridge": "C7 set_world | reached bridge: set_world/rule/R-WORLD-AT-LEAST-ONE",
    "C7 structured error shape": "C7 get_object | error shape: get_object/required/name: isError=true structuredContent=true",
    "C7 original schema no longer the authority": "C7 get_object | differs from original schema: get_object/positive/min: original=false bridge=true",
    "C8 bound removed from publication": "C8 create_light | unregistered gap: create_light/limit/create_light.energy.maximum/beyond",
    "C8 register entry without runtime-only rule": "C8 set_world | bad rule reference: set_world/rule/R-WORLD-AT-LEAST-ONE",
    "C9 nested default": "C9 edit_mesh | default at '.selection.indices'",
    "C10 variant lost": "C10 edit_mesh | variants differ at '': missing=[\"bisect\"] unexpected=[]",
    "C11 silent description change": "C11 get_object | publication differs from golden at /inputSchema/description",
    "C12 duplicate id": "C12 get_object | duplicate id: get_object/positive/min",
    "C12 limit loses its reject vector": "C12 create_light | one-sided limit without reason: create_light.energy.maximum",
    "C12 limit bound no longer probed": "C12 create_light | limit accept vector misses its bound: create_light.energy.maximum",
    "C12 limit points at the wrong field": "C12 create_light | limit accept vector misses its bound: create_light.rotation_euler.0.maximum",
    "C12 reject vector not isolated": "C12 get_object | not field-isolated: get_object/type/name",
    "C12 reference file edited": "C12 * | reference file differs from manifest: limits.json",
    "C13 hint missing": "C13 add_modifier | width: hint missing or unreadable",
    "C13 hint names the wrong variant": "C13 add_modifier | width: hint content wrong: modifier_type {\"solidify\":{\"default\":0.1}}",
    "C13 hint states the wrong default": "C13 edit_mesh | factor: hint content wrong: operation {\"smooth\":{\"default\":1}}",
    "C13 hint says optional for required": "C13 edit_mesh | offset: hint content wrong: operation {\"bevel\":\"optional\"}",
    "C13 voluntary hint with wrong content": "C13 add_modifier | modifier_name: hint content wrong: modifier_type {\"bevel\":\"required\"}",
    "C13 wrong nested hint": "C13 edit_mesh | selection.indices: hint content wrong: mode {\"all\":\"required\"}",
    "C13 unproven inventory claim": "C13 edit_mesh | inventory claim unproven: bevel.offset required",
    "C14 output schema lost": "C14 get_mesh | output schema missing or not an object",
    "C15 projection adds a value": "C15 add_modifier | registered schema alters input: add_modifier/positive/bevel.min: width expected=<absent> observed=0.1",
    "C15 projection removes a value": "C15 add_modifier | registered schema alters input: add_modifier/positive/bevel.max: width expected=0.2 observed=<absent>",
    "C15 wire default changed": "C15 render_preview | wire arguments: render_preview/positive/min: samples expected=16 observed=32"
  };

  // label, change, exactly expected "RULE tool" keys; PRIMARY names the exact violation that must be among them.
  const cases: [string, Parameters<typeof mutated>[0], string[]][] = [
    ["C0 tool disappears", (c) => { c.tools = c.tools.filter((t) => t.name !== "blender_get_status"); }, ["C0 get_status", "C11 get_status"]],
    ["C1 root combinator", (_c, s) => { (s("edit_mesh") as Record<string, unknown>).anyOf = [{}]; }, ["C1 edit_mesh", "C11 edit_mesh"]],
    ["C2 opened object", (_c, s) => { delete (s("create_light") as Record<string, unknown>).additionalProperties; }, ["C11 create_light", "C2 create_light", "C8 create_light"]],
    ["C2 opened nested object", (_c, s) => { delete (s("edit_mesh").properties.selection as Record<string, unknown>).additionalProperties; }, ["C11 edit_mesh", "C2 edit_mesh", "C8 edit_mesh"]],
    ["C3 property lost", (_c, s) => { delete s("add_modifier").properties.mirror_object_name; }, ["C11 add_modifier", "C13 add_modifier", "C3 add_modifier", "C5 add_modifier", "C8 add_modifier"]],
    ["C4 required dropped", (_c, s) => { s("rename_object").required = ["current_name"]; }, ["C11 rename_object", "C4 rename_object", "C8 rename_object"]],
    ["C4 false required", (_c, s) => { s("get_scene_summary").required = ["max_objects"]; }, ["C11 get_scene_summary", "C4 get_scene_summary", "C5 get_scene_summary"]],
    ["C5 bound tightened", (_c, s) => { s("render_preview").properties.samples!.maximum = 63; }, ["C11 render_preview", "C5 render_preview"]],
    ["C6 valid refused", (c) => flip(c, "boolean/positive/min", false), ["C15 boolean", "C6 boolean"]],
    ["C7 invalid reaches bridge", (c) => flip(c, "set_world/rule/R-WORLD-AT-LEAST-ONE", true), ["C7 set_world", "C8 set_world"]],
    ["C7 structured error shape", (c) => { const id = "get_object/required/name"; c.observations.set(id, { ...c.observations.get(id)!, hasStructuredContent: true }); }, ["C7 get_object"]],
    ["C7 original schema no longer the authority", (c) => { c.originalVerdicts.set("get_object/positive/min", false); }, ["C7 get_object"]],
    ["C8 bound removed from publication", (_c, s) => { delete s("create_light").properties.energy!.maximum; }, ["C11 create_light", "C8 create_light"]],
    ["C8 register entry without runtime-only rule", (c) => { c.gaps = c.gaps.map((g) => (g.vector === "set_world/rule/R-WORLD-AT-LEAST-ONE" ? { ...g, rule: "F-BOUND" } : g)); }, ["C8 set_world"]],
    ["C9 nested default", (_c, s) => { s("edit_mesh").properties.selection!.properties.indices!.default = [0]; }, ["C11 edit_mesh", "C9 edit_mesh"]],
    ["C10 variant lost", (_c, s) => { s("edit_mesh").properties.operation!.enum = s("edit_mesh").properties.operation!.enum.filter((v) => v !== "bisect"); }, ["C10 edit_mesh", "C11 edit_mesh", "C5 edit_mesh", "C8 edit_mesh"]],
    ["C11 silent description change", (_c, s) => { (s("get_object") as Record<string, unknown>).description = "x"; }, ["C11 get_object"]],
    ["C12 duplicate id", (c) => { c.vectors.push({ ...vector("get_object/positive/min") }); }, ["C12 *", "C12 get_object"]],
    ["C12 limit loses its reject vector", (c) => { c.limits = c.limits.map((l) => (l.id === "create_light.energy.maximum" ? without(l, "reject") : l)); }, ["C12 create_light"]],
    ["C12 limit bound no longer probed", (c) => { c.limits = c.limits.map((l) => (l.id === "create_light.energy.maximum" ? { ...l, bound: 2000000 } : l)); }, ["C12 create_light"]],
    ["C12 limit points at the wrong field", (c) => { c.limits = c.limits.map((l) => (l.id === "create_light.rotation_euler.0.maximum" ? { ...l, path: "location.0" } : l)); }, ["C12 create_light"]],
    ["C12 reject vector not isolated", (c) => { c.vectors = c.vectors.map((v) => (v.id === "get_object/type/name" ? { ...v, changed: ["name", "other"] } : v)); }, ["C12 get_object"]],
    ["C12 reference file edited", (c) => { c.fileHashes["limits.json"] = "0".repeat(64); }, ["C12 *"]],
    ["C13 hint missing", (_c, s) => { delete s("add_modifier").properties.width!.description; }, ["C11 add_modifier", "C13 add_modifier"]],
    ["C13 hint names the wrong variant", (_c, s) => { s("add_modifier").properties.width!.description = "Variants(modifier_type): {\"solidify\":{\"default\":0.1}}"; }, ["C11 add_modifier", "C13 add_modifier"]],
    ["C13 hint states the wrong default", (_c, s) => { s("edit_mesh").properties.factor!.description = "Variants(operation): {\"smooth\":{\"default\":1}}"; }, ["C11 edit_mesh", "C13 edit_mesh"]],
    ["C13 hint says optional for required", (_c, s) => { s("edit_mesh").properties.offset!.description = "Variants(operation): {\"bevel\":\"optional\"}"; }, ["C11 edit_mesh", "C13 edit_mesh"]],
    ["C13 voluntary hint with wrong content", (_c, s) => { s("add_modifier").properties.modifier_name!.description = "Variants(modifier_type): {\"bevel\":\"required\"}"; }, ["C11 add_modifier", "C13 add_modifier"]],
    ["C13 wrong nested hint", (_c, s) => { s("edit_mesh").properties.selection!.properties.indices!.description = "Variants(mode): {\"all\":\"required\"}"; }, ["C11 edit_mesh", "C13 edit_mesh"]],
    ["C13 unproven inventory claim", (c) => { c.requiredProbes.set("edit_mesh|bevel|offset", false); }, ["C13 edit_mesh"]],
    ["C14 output schema lost", (c) => { delete c.tools.find((t) => t.name === "blender_get_mesh")!.outputSchema; }, ["C11 get_mesh", "C14 get_mesh"]],
    ["C15 projection adds a value", (c) => { const id = "add_modifier/positive/bevel.min"; c.projectionOutputs.set(id, { ...vector(id).args, width: 0.1 }); }, ["C15 add_modifier"]],
    ["C15 projection removes a value", (c) => { const id = "add_modifier/positive/bevel.max"; c.projectionOutputs.set(id, without(vector(id).args, "width")); }, ["C15 add_modifier"]],
    ["C15 wire default changed", (c) => { const id = "render_preview/positive/min"; c.observations.set(id, { ...c.observations.get(id)!, wire: { ...vector(id).wire, samples: 32 } }); }, ["C15 render_preview"]]
  ];

  it.each(cases)("%s", (label, change, expected) => {
    expect(mutated(change)).toEqual([...expected].sort());
    // Rule and tool alone would let a different violation pass for the intended one.
    expect(lastLines.filter((line) => line.startsWith(PRIMARY[label]!)), PRIMARY[label]).not.toHaveLength(0);
  });

  it("every rule C0-C15 has at least one counterprobe", () => {
    const covered = new Set(cases.flatMap(([, , expected]) => expected.map((e) => e.split(" ")[0])));
    for (let i = 0; i <= 15; i += 1) expect(covered, `C${i}`).toContain(`C${i}`);
  });

  it("the reference run itself is unaffected by the probes", () => {
    expect(summarise(evaluate(reference))).toEqual([]);
  });
});


// S1-R3. Field isolation (every rejected vector) and rule isolation (runtime-only vectors only) are separate claims.
describe("rule isolation", () => {
  const issuesOf = (tool: string, args: unknown) => {
    const result = TOOL_DEFINITIONS.find((d) => d.operation === tool)!.inputSchema.safeParse(args);
    return result.success ? [] : result.error.issues.map((i) => ({ code: i.code ?? "unknown", path: i.path.join("."), ...(i.code === "unrecognized_keys" ? { keys: i.keys } : {}) }));
  };
  /** Replaces one vector, recording what the original runtime really says about the new arguments. */
  const withVector = (id: string, change: (v: Vector) => Vector): string[] => {
    mutated((copy) => {
      const next = change(vector(id));
      copy.vectors = copy.vectors.map((v) => (v.id === id ? next : v));
      copy.originalIssues.set(id, issuesOf(next.tool, next.args));
    });
    return lastLines.filter((line) => line.startsWith("C12 "));
  };

  it("has a predicate for every runtime-only rule and for nothing else", () => {
    expect(Object.keys(PREDICATES).sort()).toEqual(reference.rules.filter((r) => !r.publishable).map((r) => r.id).sort());
  });

  it("every predicate fires on at least one vector of its own rule", () => {
    for (const id of Object.keys(PREDICATES)) {
      const own = reference.vectors.filter((v) => v.rule === id);
      expect(own.length, id).toBeGreaterThan(0);
      for (const v of own) expect(PREDICATES[id]!.violated(v.args, v.tool, reference.inventory), v.id).toBe(true);
    }
  });

  it("still reports a rejected runtime-only vector without any recorded runtime issue", () => {
    const id = "set_world/rule/R-WORLD-AT-LEAST-ONE";
    mutated((copy) => { copy.originalIssues.delete(id); });
    expect(lastLines.filter((line) => line.startsWith("C12 "))).toEqual([`C12 set_world | rule isolation: ${id}: no runtime issue recorded`]);
  });

  it("detects a vector that violates two runtime-only rules while staying field-isolated", () => {
    const id = "create_curve/rule/R-CURVE-WEIGHT-NURBS-ONLY";
    expect(withVector(id, (v) => ({ ...v, args: { ...v.args, points: [{ co: [0, 0, 0], weight: 1 }, { co: [0, 0, 0] }] } }))).toEqual([
      `C12 create_curve | rule isolation: ${id}: expected only R-CURVE-WEIGHT-NURBS-ONLY, violated ["R-CURVE-NO-COINCIDENT","R-CURVE-WEIGHT-NURBS-ONLY"]`
    ]);
  });

  it("detects a field-level defect hidden next to a runtime-only rule", () => {
    const id = "create_or_update_camera/rule/R-CAMERA-CLIP-ORDER";
    expect(withVector(id, (v) => ({ ...v, args: { ...v.args, clip_start: 20000 } }))).toEqual([
      `C12 create_or_update_camera | rule isolation: ${id}: additional field-level issue too_big at 'clip_start'`
    ]);
  });

  it("detects a vector filed under the wrong runtime-only rule", () => {
    const id = "save_copy/rule/R-PATH-SUFFIX";
    expect(withVector(id, (v) => ({ ...v, rule: "R-PATH-NO-TRAVERSAL" }))).toContain(
      `C12 save_copy | rule isolation: ${id}: expected only R-PATH-NO-TRAVERSAL, violated ["R-PATH-SUFFIX"]`
    );
  });

  it("detects an accepted vector that violates a runtime-only rule", () => {
    const id = "boolean/positive/min";
    expect(withVector(id, (v) => ({ ...v, args: { ...v.args, new_name: "A" } }))).toContain(
      `C12 boolean | accepted vector violates a runtime-only rule: ${id}: ["R-BOOLEAN-DISTINCT"]`
    );
  });

  it("documents why field isolation alone proves no rule isolation for field-level vectors", () => {
    // One changed field, and the runtime reports a field bound AND a cross-field rule. No rule isolation is claimed here.
    const v = vector("create_mesh/limit/create_mesh.faces.0.0.maximum/beyond");
    expect(reference.rules.find((r) => r.id === v.rule)!.publishable).toBe(true);
    expect(issuesOf(v.tool, v.args).map((i) => i.code)).toEqual(["too_big", "custom"]);
    expect(PREDICATES["R-MESH-INDEX-RANGE"]!.violated(v.args, v.tool, reference.inventory)).toBe(true);
  });

  it("checks the Zod behaviour that part (b) relies on: field defects are not hidden behind each other or behind refinements", () => {
    expect(issuesOf("render_preview", { width: 1, height: 3000 }).map((i) => i.path)).toEqual(["width", "height"]);
    expect(issuesOf("create_or_update_camera", { camera_name: "C", clip_start: 20000, clip_end: 5 }).map((i) => i.code)).toContain("too_big");
    expect(issuesOf("create_mesh", { name: "A", vertices: [[0, 0, 0]], faces: [[0, 1, 6291456]] }).map((i) => i.code)).toContain("too_big");
  });
});

// S1-R4. Combinators, conditionals, negation and references are forbidden at ANY depth of a projected
// schema, even after a golden update.
describe("no forbidden keywords inside projected schemas", () => {
  type Any = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  /** Changes add_modifier or edit_mesh and lets the golden follow, as after an approved golden update. */
  const c1Lines = (tool: string, change: (schema: Any) => void): string[] => {
    mutated((copy, schema) => {
      change(schema(tool));
      copy.golden = { ...copy.golden, tools: JSON.parse(JSON.stringify(copy.tools)) as Facts["tools"] };
    });
    return lastLines.filter((line) => line.startsWith("C1 "));
  };
  const line = (tool: string, keyword: string, at: string) => `C1 ${tool} | forbidden keyword in projected schema: ${keyword} at ${at}`;

  /* eslint-disable @typescript-eslint/no-unsafe-member-access, @typescript-eslint/no-unsafe-assignment */
  const probes: [string, string, (s: Any) => void, [string, string][]][] = [
    ["anyOf replacing a property", "add_modifier", (s) => { s.properties.width = { description: s.properties.width.description, anyOf: [{ type: "number", minimum: 0, maximum: 10000 }] }; }, [["anyOf", "/properties/width"]]],
    ["oneOf on array items", "add_modifier", (s) => { s.properties.use_axis.items = { oneOf: [{ type: "boolean" }] }; }, [["oneOf", "/properties/use_axis/items"]]],
    ["allOf wrapping a property", "add_modifier", (s) => { s.properties.object_name = { allOf: [s.properties.object_name] }; }, [["allOf", "/properties/object_name"]]],
    ["oneOf deep inside the nested object", "edit_mesh", (s) => { s.properties.selection.properties.indices.items = { oneOf: [s.properties.selection.properties.indices.items] }; }, [["oneOf", "/properties/selection/properties/indices/items"]]],
    ["combinator inside a combinator", "edit_mesh", (s) => { s.properties.delta.items = { anyOf: [{ allOf: [s.properties.delta.items] }] }; }, [["anyOf", "/properties/delta/items"], ["allOf", "/properties/delta/items/anyOf/0"]]],
    ["anyOf in additionalProperties", "add_modifier", (s) => { s.properties.merge.additionalProperties = { anyOf: [{}] }; }, [["anyOf", "/properties/merge/additionalProperties"]]],
    ["anyOf under a rarely used keyword", "add_modifier", (s) => { s.properties.use_axis.contains = { anyOf: [{}] }; }, [["anyOf", "/properties/use_axis/contains"]]],
    ["not on a property", "add_modifier", (s) => { s.properties.modifier_name.not = { const: "x" }; }, [["not", "/properties/modifier_name"]]],
    ["not at the root", "edit_mesh", (s) => { s.not = { required: ["zz"] }; }, [["not", "/"]]],
    ["if deep inside the nested object", "edit_mesh", (s) => { s.properties.selection.properties.indices.if = { maxItems: 1 }; }, [["if", "/properties/selection/properties/indices"]]],
    ["then on array items", "edit_mesh", (s) => { s.properties.delta.items.then = { type: "number" }; }, [["then", "/properties/delta/items"]]],
    ["else on the nested object", "edit_mesh", (s) => { s.properties.selection.else = { required: ["indices"] }; }, [["else", "/properties/selection"]]],
    ["a complete conditional expressing a variant rule", "edit_mesh", (s) => {
      s.if = { properties: { operation: { const: "bevel" } } };
      s.then = { required: ["offset"] };
      s.else = { not: { required: ["offset"] } };
    }, [["if", "/"], ["then", "/"], ["else", "/"], ["not", "/else"]]],
    ["combinator hidden behind $defs and $ref", "add_modifier", (s) => { s.$defs = { w: { anyOf: [{ type: "string", minLength: 1, maxLength: 128 }] } }; s.properties.object_name = { $ref: "#/$defs/w" }; }, [["$ref", "/properties/object_name"], ["anyOf", "/$defs/w"]]]
  ];
  /* eslint-enable @typescript-eslint/no-unsafe-member-access, @typescript-eslint/no-unsafe-assignment */

  it.each(probes)("reports %s", (_label, tool, change, expected) => {
    expect(c1Lines(tool, change)).toEqual(expected.map(([keyword, at]) => line(tool, keyword, at)).sort());
  });

  it("does not report properties named like conditionals, or such words in data values", () => {
    const lines_ = c1Lines("add_modifier", (s) => {
      /* eslint-disable @typescript-eslint/no-unsafe-member-access */
      for (const name of ["not", "if", "then", "else"]) s.properties[name] = { type: "string", default: { not: 1, if: 2 }, enum: ["then", "else"] };
      /* eslint-enable @typescript-eslint/no-unsafe-member-access */
    });
    expect(lines_).toEqual([]);
  });

  it("does not mistake property names or data values for keywords", () => {
    const found: string[] = [];
    walkSchema(
      { type: "object", properties: { anyOf: { type: "string", default: { oneOf: 1 }, enum: ["allOf"] }, $ref: { type: "number", examples: [{ anyOf: [] }] } }, required: ["anyOf"] },
      (node) => found.push(...["oneOf", "anyOf", "allOf", "$ref"].filter((k) => k in node))
    );
    expect(found).toEqual([]);
  });

  it("walks defaults and open objects under every schema keyword (C2 and C9 share the traversal)", () => {
    const seen: string[] = [];
    walkSchema({ $defs: { a: { default: 1 } }, patternProperties: { "^x": { default: 2 } }, if: { default: 3 }, items: [{ default: 4 }] }, (node, _p, pointer) => {
      if ("default" in node) seen.push(pointer);
    });
    expect(seen.sort()).toEqual(["/$defs/a", "/if", "/items/0", "/patternProperties/^x"]);
  });
});

// S1-R1. The stand-ins are NOT implementations: they only know, from the test itself, which probe must be refused.
describe("G1 observes the order of check and connect", () => {
  const mustRefuse = (): Error | undefined => {
    const probe = TOOL_DEFINITIONS.find((d) => d.name === probeName);
    return probe && unsupportedProbes.has(probe.inputSchema) ? new Error(`cannot publish ${probeName}`) : undefined;
  };
  const checkBeforeConnect: StartServer = async (...parameters) => {
    const refusal = mustRefuse();
    if (refusal) throw refusal;
    return startStdioServer(...parameters);
  };
  const checkAfterConnect: StartServer = async (...parameters) => {
    const refusal = mustRefuse();
    if (!refusal) return startStdioServer(...parameters);
    // Let this stand-in reach the transport without triggering the real startup guard first.
    const index = TOOL_DEFINITIONS.findIndex((tool) => tool.name === probeName);
    const probe = TOOL_DEFINITIONS[index]!;
    TOOL_DEFINITIONS[index] = { ...probe, inputSchema: z.strictObject({ guard_control: z.string() }) };
    try {
      const running = await startStdioServer(...parameters);
      await running.close("stdin_end");
    } finally {
      TOOL_DEFINITIONS[index] = probe;
    }
    throw refusal;
  };
  const labels = Object.keys(UNSUPPORTED);
  const healthy = ["unmodified catalogue", ...Object.keys(SUPPORTED).map((l) => `supported construct ${l}`)];

  it("passes an implementation that refuses before connecting", async () => {
    expect(await checkFailClosed(checkBeforeConnect)).toEqual([]);
  }, 60000);

  it("fails an implementation that refuses only after the transport was connected, for every construct", async () => {
    expect((await checkFailClosed(checkAfterConnect)).map((v) => v.subject)).toEqual(
      labels.flatMap((label) => [`transport was connected before the refusal: ${label}`, `injected streams were used before the refusal: ${label}`])
    );
  }, 60000);

  it("fails a refusal that does not name the tool", async () => {
    const unnamed: StartServer = async (...parameters) => {
      if (mustRefuse()) throw new Error("cannot publish");
      return startStdioServer(...parameters);
    };
    expect((await checkFailClosed(unnamed)).map((v) => v.subject)).toEqual(labels.map((label) => `error does not name the tool: ${label}`));
  }, 60000);

  it("fails a start that bypasses the instrumentation (the positive control is not vacuous)", async () => {
    const neverConnects: StartServer = () => {
      const refusal = mustRefuse();
      return refusal ? Promise.reject(refusal) : Promise.resolve({ close: () => Promise.resolve() });
    };
    const subjects = (await checkFailClosed(neverConnects)).map((v) => v.subject);
    expect(subjects).toEqual(healthy.map((label) => `${label}: connect observed 0 times and transport start 0 times on a successful start`));
  }, 60000);

  it("fails an implementation that refuses everything", async () => {
    const refusesEverything: StartServer = () => Promise.reject(new Error(`cannot publish ${probeName}`));
    expect((await checkFailClosed(refusesEverything)).map((v) => v.subject)).toEqual(healthy.map((label) => `${label} refused`));
  }, 60000);

  it("fails an implementation that touches process stdio instead of the injected streams before refusing", async () => {
    const usesProcessStdio: StartServer = async (...parameters) => {
      const refusal = mustRefuse();
      if (refusal) {
        // An "end" listener is enough to be observed and does not start reading from the real stdin.
        const listener = () => {};
        process.stdin.on("end", listener);
        process.stdin.off("end", listener);
        throw refusal;
      }
      return startStdioServer(...parameters);
    };
    expect((await checkFailClosed(usesProcessStdio)).map((v) => v.subject)).toEqual(
      labels.map((label) => `process stdio was used before the refusal: ${label}`)
    );
  }, 60000);
});

describe("supporting machinery", () => {
  it("expander matches the shared literal expectations", () => {
    for (const { input, expected } of loadSelftest()) expect(expand(input)).toEqual(expected);
  });

  it("large directives have the intended sizes", () => {
    for (const [directive, n] of [["$pairs", 16385], ["$triples", 8193]] as const) {
      const out = expand({ [directive]: n }) as number[][];
      expect(out).toHaveLength(n);
      expect(new Set(out.map(String)).size).toBe(n);
      expect(Math.max(...out.flat())).toBeLessThan(200);
    }
  });

  it("hint parser accepts only the defined grammar", () => {
    expect(parseHint("text Variants(t): {\"a\":\"required\"}")).toEqual({ tag: "t", usage: { a: "required" } });
    for (const bad of [undefined, "", "Variants(t): a required", "Variants(t): {\"a\":\"required\"} trailing"]) expect(parseHint(bad)).toBeUndefined();
  });

  it("guard fixtures are present and scanners are not vacuous", () => {
    expect(Object.keys(UNSUPPORTED).length).toBeGreaterThanOrEqual(10);
    expect(Object.keys(SUPPORTED)).toContain("discriminated-union");
    for (const bad of ["a._zod.def", "b._def.shape", "c['_zod']", "d[\"_def\"]"]) expect(zodInternalUses(bad), bad).toBe(true);
    expect(zodInternalUses("union.options.map((o) => o.shape); const x = _defaults;")).toBe(false);
    for (const bad of ["write" + "FileSync(p, s)", "expect(x).toMatch" + "Snapshot()", "Path(p).write_" + "text(s)", "open" + "(p, 'w')"])
      expect(WRITE_APIS.test(bad), bad).toBe(true);
    expect(WRITE_APIS.test("readFileSync(path, 'utf8')")).toBe(false);
  });

  it("reference hashes cover every data file", () => {
    expect(Object.keys(hashReferenceFiles()).length).toBeGreaterThanOrEqual(45);
  });

  const classifications: [string, unknown, unknown, string][] = [
    ["property removed", { properties: { a: {} } }, { properties: {} }, "breaking"],
    ["optional property added", { properties: {} }, { properties: { a: {} } }, "compatible"],
    ["required property added", { properties: {} }, { properties: { a: {} }, required: ["a"] }, "breaking"],
    ["became required", { properties: { a: {} } }, { properties: { a: {} }, required: ["a"] }, "breaking"],
    ["enum value removed", { enum: [1, 2] }, { enum: [1] }, "breaking"],
    ["enum value added", { enum: [1] }, { enum: [1, 2] }, "review"],
    ["maximum tightened", { maximum: 5 }, { maximum: 4 }, "breaking"],
    ["maximum added", {}, { maximum: 4 }, "breaking"],
    ["minimum widened", { minimum: 5 }, { minimum: 4 }, "review"],
    ["type changed", { type: "number" }, { type: "string" }, "breaking"],
    ["closed", {}, { additionalProperties: false }, "breaking"],
    ["default changed", { default: 1 }, { default: 2 }, "review"],
    ["unknown keyword", {}, { pattern: "x" }, "breaking"],
    ["item bound", { items: { maximum: 2 } }, { items: { maximum: 1 } }, "breaking"]
  ];
  it.each(classifications)("classifies %s", (_label, before, after, expected) => {
    expect(classifyDiff(before, after).map((c) => c.class)).toEqual([expected]);
  });

  const referenceReport: Report = { complete: true, vectors: 10, violations: ["C2 a | old"] };
  const run = (violations: string[], extra: Partial<Report> = {}) => REPORT_PREFIX + JSON.stringify({ complete: true, vectors: 10, violations, ...extra });
  const wanted = "C5 b | refused by publication: b/limit/x/at";
  const expectation = { appears: [wanted] };

  it("oracle counts exactly the expected change", () => {
    expect(judge({ exitCode: 1, output: run(["C2 a | old", wanted]) }, referenceReport, expectation)).toBeNull();
  });

  it.each<[string, number | null, string]>([
    ["no violations, exit 0", 0, run([])],
    ["crash exit code with a matching report", 139, run(["C2 a | old", wanted])],
    ["internal error exit code", 70, run(["C2 a | old", wanted])],
    ["killed process", null, run(["C2 a | old", wanted])],
    ["exit 1 without a report", 1, "TypeError: x"],
    ["two reports", 1, `${run(["C2 a | old", wanted])}\n${run(["C2 a | old", wanted])}`],
    ["truncated report", 1, run(["C2 a | old", wanted]).slice(0, -3)],
    ["foreign violation only", 1, run(["C2 a | old", "C9 z | other"])],
    ["same rule and tool, other vector", 1, run(["C2 a | old", "C5 b | refused by publication: b/limit/y/at"])],
    ["same rule, tool and vector, other reason", 1, run(["C2 a | old", wanted + ": data/y must be <= 1"])],
    ["bare rule and tool", 1, run(["C2 a | old", "C5 b"])],
    ["expected plus foreign violation of the same rule and tool", 1, run(["C2 a | old", wanted, "C5 b | refused by publication: b/limit/y/at"])],
    ["expected plus foreign violation", 1, run(["C2 a | old", wanted, "C9 z | other"])],
    ["expected line reported twice", 1, run(["C2 a | old", wanted, wanted])],
    ["reference line additionally repeated", 1, run(["C2 a | old", "C2 a | old", wanted])],
    ["reference violation vanished unexpectedly", 1, run([wanted])],
    ["nothing new", 1, run(["C2 a | old"])],
    ["vectors skipped", 1, run(["C2 a | old", wanted], { vectors: 9 })],
    ["empty run", 1, run(["C2 a | old", wanted], { vectors: 0 })]
  ])("oracle rejects: %s", (_label, exitCode, output) => {
    expect(judge({ exitCode, output }, referenceReport, expectation)).not.toBeNull();
  });

  it("oracle refuses an empty expectation", () => {
    expect(judge({ exitCode: 1, output: run(["C2 a | old"]) }, referenceReport, { appears: [] })).not.toBeNull();
  });
});
