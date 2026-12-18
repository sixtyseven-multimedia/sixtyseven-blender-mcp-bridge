// The contract rules C0-C15 as a pure function: facts in, violations out.
import { z } from "zod";
import { isDeepStrictEqual } from "node:util";
import { AjvJsonSchemaValidator } from "@modelcontextprotocol/sdk/validation/ajv";
import type { Gap, Inventory, Limit, Manifest, PublishedTool, Rule, Spec, Variants, Vector, Golden, Json } from "./data.js";
import type { Observation } from "./harness.js";
import { PREDICATES, violatedRules } from "./rule-predicates.js";

const geometryValidationError = z.object({
  ok: z.literal(false),
  error: z.object({
    code: z.literal("VALIDATION_ERROR"),
    details: z.object({
      issues: z.array(z.object({ path: z.array(z.union([z.string(), z.number()])), message: z.string() })).min(1)
    })
  })
});

export interface Violation {
  rule: string;
  tool: string;
  subject: string;
}

export interface RuntimeIssue {
  code: string;
  path: string;
  keys?: string[];
}

/**
 * Issue shapes that a runtime-only rule may produce. Anything else is a field-level (publishable) complaint.
 * Variant rules of the two unions surface as Zod structural codes, so their exact shape is spelled out.
 */
const isRuntimeOnlyIssue = (rule: string, changed: string[], issue: RuntimeIssue): boolean => {
  if (rule.startsWith("R-UNION-FOREIGN-FIELD-")) return issue.code === "unrecognized_keys" && issue.path === "" && isDeepStrictEqual(issue.keys, changed);
  if (rule === "R-UNION-VARIANT-REQUIRED" || rule === "R-ADD-MODIFIER-BOOLEAN-OPERAND") return ["invalid_type", "invalid_union"].includes(issue.code) && isDeepStrictEqual([issue.path], changed);
  if (rule === "R-SELECTION-ALL-NO-INDICES") return issue.code === "unrecognized_keys" && issue.path === "selection" && isDeepStrictEqual(issue.keys, ["indices"]);
  if (rule === "R-SELECTION-INDICES-REQUIRED") return issue.code === "invalid_type" && issue.path === "selection.indices";
  return issue.code === "custom";
};

export interface Facts {
  tools: PublishedTool[];
  vectors: Vector[];
  observations: Map<string, Observation>;
  /** What the unchanged original runtime schema reports for each rejected vector. */
  originalIssues: Map<string, RuntimeIssue[]>;
  /** Verdict of the unchanged original runtime schema (the union), per vector id. */
  originalVerdicts: Map<string, boolean>;
  /** Parse output of the registered input schema, per accepted vector id of projected tools. */
  projectionOutputs: Map<string, unknown>;
  /** "tool|variant|field" claims of the inventory ("required") that were probed: true = runtime rejected the omission. */
  requiredProbes: Map<string, boolean>;
  runtimeSchemas: Record<string, unknown>;
  inventory: Inventory;
  limits: Limit[];
  rules: Rule[];
  gaps: Gap[];
  golden: Golden;
  manifest: Manifest;
  fileHashes: Record<string, string>;
}

type Schema = Record<string, unknown>;
const isSchema = (v: unknown): v is Schema => typeof v === "object" && v !== null && !Array.isArray(v);
const properties = (s: unknown): Record<string, unknown> => (isSchema(s) && isSchema(s.properties) ? s.properties : {});
const sorted = (a: Iterable<string>): string[] => [...a].sort();

/** Keywords whose value maps NAMES to subschemas: the names are never keywords. */
const NAME_MAPS = new Set(["properties", "patternProperties", "$defs", "definitions", "dependentSchemas"]);
/** Keywords whose value is data, not a schema. */
const DATA_KEYWORDS = new Set(["default", "const", "enum", "examples", "required", "description", "title"]);

/**
 * Visits EVERY subschema, whatever keyword holds it. `path` is the short dotted field path used in subjects,
 * `pointer` the exact JSON pointer. Property names and data values are not interpreted as keywords.
 */
export const walkSchema = (schema: unknown, visit: (node: Schema, path: string, pointer: string) => void, path = "", pointer = ""): void => {
  if (!isSchema(schema)) return;
  visit(schema, path, pointer);
  for (const [keyword, value] of Object.entries(schema)) {
    if (DATA_KEYWORDS.has(keyword)) continue;
    if (NAME_MAPS.has(keyword) && isSchema(value)) {
      for (const [name, child] of Object.entries(value))
        walkSchema(child, visit, keyword === "properties" ? `${path}.${name}` : `${path}<${keyword}:${name}>`, `${pointer}/${keyword}/${name}`);
    } else if (Array.isArray(value)) {
      value.forEach((child, i) => walkSchema(child, visit, path, `${pointer}/${keyword}/${i}`));
    } else {
      walkSchema(value, visit, `${path}[]`, `${pointer}/${keyword}`);
    }
  }
};

/**
 * Not allowed anywhere inside a projected input schema: combinators, conditionals and negation.
 * References are included because they can hide any of these.
 */
const FORBIDDEN_IN_PROJECTION = ["oneOf", "anyOf", "allOf", "not", "if", "then", "else", "$ref", "$dynamicRef"];

/** Key-sorted JSON, so that equal values always print identically. */
export const canonical = (value: unknown): string =>
  value === undefined
    ? "<absent>"
    : JSON.stringify(value, (_k, v: unknown) => (isSchema(v) ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : 1))) : v));

/** Smallest differing JSON pointers between two documents, with both values. */
export const differences = (expected: unknown, actual: unknown, pointer = ""): string[] => {
  if (isDeepStrictEqual(expected, actual)) return [];
  const sameArrays = Array.isArray(expected) && Array.isArray(actual) && expected.length === actual.length;
  if ((isSchema(expected) && isSchema(actual)) || sameArrays) {
    const a: Record<string, unknown> = { ...(expected as object) };
    const b: Record<string, unknown> = { ...(actual as object) };
    return sorted(new Set([...Object.keys(a), ...Object.keys(b)])).flatMap((k) => differences(a[k], b[k], `${pointer}/${k}`));
  }
  return [`${pointer || "/"}: golden=${canonical(expected)} observed=${canonical(actual)}`];
};

const setDifference = (expected: string[], actual: string[]): string =>
  `missing=${canonical(expected.filter((x) => !actual.includes(x)))} unexpected=${canonical(actual.filter((x) => !expected.includes(x)))}`;

const keyDifferences = (expected: unknown, actual: unknown): string => {
  const a = (isSchema(expected) ? expected : {});
  const b = (isSchema(actual) ? actual : {});
  return sorted(new Set([...Object.keys(a), ...Object.keys(b)]))
    .filter((k) => !isDeepStrictEqual(a[k], b[k]))
    .map((k) => `${k} expected=${canonical(a[k])} observed=${canonical(b[k])}`)
    .join("; ");
};

export const fieldsOf = (v: Variants): string[] => sorted(new Set(Object.values(v.variants).flatMap((f) => Object.keys(f))));
export const requiredOf = (v: Variants): string[] =>
  fieldsOf(v).filter((field) => Object.values(v.variants).every((f) => f[field] === "required"));

const nestedNode = (root: unknown, path: string): unknown =>
  path.endsWith("[]") ? (properties(root)[path.slice(0, -2)] as Schema | undefined)?.items : properties(root)[path];

/** Variant hint grammar: the description ends with `Variants(<tag>): <JSON {variant: "required"|"optional"|{"default":x}}>`. */
export const parseHint = (description: unknown): { tag: string; usage: unknown } | undefined => {
  if (typeof description !== "string") return undefined;
  const match = /Variants\((\w+)\): (\{.*\})$/s.exec(description);
  if (!match) return undefined;
  try {
    return { tag: match[1]!, usage: JSON.parse(match[2]!) as unknown };
  } catch {
    return undefined;
  }
};

const checkHints = (schema: unknown, shape: Variants, report: (subject: string) => void, prefix: string): void => {
  const tag = shape.tag;
  if (!tag) return;
  const all = Object.keys(shape.variants);
  for (const field of fieldsOf(shape)) {
    if (field === tag) continue;
    const usage: Record<string, Spec> = {};
    for (const variant of all) {
      const spec = shape.variants[variant]![field];
      if (spec !== undefined) usage[variant] = spec;
    }
    // R4: fields not used by every variant need a hint. R1: so does every default, and any difference between variants.
    // A field that is uniformly "required" or uniformly "optional" in all variants needs none.
    const specs = Object.values(usage);
    const needed =
      specs.length < all.length ||
      specs.some((s) => typeof s === "object") ||
      specs.some((s) => !isDeepStrictEqual(s, specs[0]));
    const description = (properties(schema)[field] as Schema | undefined)?.description;
    const hint = parseHint(description);
    const claimsVariants = typeof description === "string" && description.includes("Variants(");
    if (!needed && !claimsVariants) continue;
    if (!hint) report(`${prefix}${field}: hint missing or unreadable`);
    else if (hint.tag !== tag || !isDeepStrictEqual(hint.usage, usage))
      report(`${prefix}${field}: hint content wrong: ${hint.tag} ${canonical(hint.usage)}`);
  }
};

const topLevelDiff = (a: Record<string, Json>, b: Record<string, Json>): string[] =>
  sorted(new Set([...Object.keys(a), ...Object.keys(b)])).filter((k) => !(k in a && k in b && isDeepStrictEqual(a[k], b[k])));

const measure = (limit: Limit, args: unknown): number | undefined => {
  let node: unknown = args;
  for (const part of limit.path.split(".")) node = (node as Record<string, unknown> | undefined)?.[part];
  // "minItems.row"/"maxItems.row": the bound applies to each row of a two-dimensional array.
  if (limit.kind.endsWith(".row")) node = Array.isArray(node) ? (node[0] as unknown) : undefined;
  if (limit.kind.includes("Length")) return typeof node === "string" ? [...node].length : undefined;
  if (limit.kind.includes("Items")) return Array.isArray(node) ? node.length : undefined;
  return typeof node === "number" ? node : undefined;
};

/** accept: exactly at the bound. reject: strictly beyond it. */
export const probesBound = (limit: Limit, args: unknown, side: "accept" | "reject"): boolean => {
  const value = measure(limit, args);
  if (value === undefined) return false;
  if (side === "accept") return value === limit.bound;
  return limit.kind.startsWith("min") ? value < limit.bound : value > limit.bound;
};

const asJson = (value: unknown): unknown => (value === undefined ? undefined : (JSON.parse(JSON.stringify(value)) as unknown));

export const evaluate = (facts: Facts): Violation[] => {
  const out: Violation[] = [];
  const add = (rule: string, tool: string, subject: string) => out.push({ rule, tool, subject });
  const { inventory, vectors } = facts;
  const byId = new Map(vectors.map((v) => [v.id, v]));
  const ajv = new AjvJsonSchemaValidator();
  const published = new Map(facts.tools.map((t) => [t.name.replace(/^blender_/, ""), t]));

  // C0 inventory
  for (const name of Object.keys(inventory.tools)) if (!published.has(name)) add("C0", name, "tool missing");
  for (const name of published.keys()) if (!(name in inventory.tools)) add("C0", name, "tool not in inventory");

  const observedGaps = new Set<string>();
  for (const [tool, shape] of Object.entries(inventory.tools)) {
    const entry = published.get(tool);
    if (!entry) continue;
    const schema = entry.inputSchema;
    const projected = inventory.projectedTools.includes(tool);

    // C1 root
    const rootCombinators = ["oneOf", "anyOf", "allOf"].filter((k) => k in schema);
    if (schema.type !== "object" || rootCombinators.length)
      add("C1", tool, `root is not a plain object: type=${canonical(schema.type)} combinators=${canonical(rootCombinators)}`);
    // C1 for projected tools: no forbidden keyword at any depth
    if (projected)
      walkSchema(schema, (node, _path, pointer) => {
        for (const keyword of FORBIDDEN_IN_PROJECTION)
          if (keyword in node) add("C1", tool, `forbidden keyword in projected schema: ${keyword} at ${pointer || "/"}`);
      });
    // C2 closed objects
    walkSchema(schema, (node, path) => {
      if (node.type === "object" && node.additionalProperties !== false)
        add("C2", tool, `open object at '${path}': additionalProperties=${canonical(node.additionalProperties)}`);
    });
    // C3 properties and C4 required, top level and inventoried nested objects
    const levels: [string, unknown, Variants][] = [["", schema, shape]];
    for (const [path, nested] of Object.entries(inventory.nested[tool] ?? {})) levels.push([path, nestedNode(schema, path), nested]);
    for (const [path, node, level] of levels) {
      const names = sorted(Object.keys(properties(node)));
      if (!isDeepStrictEqual(names, fieldsOf(level))) add("C3", tool, `properties differ at '${path}': ${setDifference(fieldsOf(level), names)}`);
      const required = isSchema(node) && Array.isArray(node.required) ? sorted(node.required as string[]) : [];
      if (!isDeepStrictEqual(required, requiredOf(level))) add("C4", tool, `required differs at '${path}': ${setDifference(requiredOf(level), required)}`);
      // C10 variants
      if (level.tag) {
        const values = (properties(node)[level.tag] as Schema | undefined)?.enum;
        const actual = Array.isArray(values) ? sorted(values as string[]) : [];
        const wanted = sorted(Object.keys(level.variants));
        if (!isDeepStrictEqual(actual, wanted)) add("C10", tool, `variants differ at '${path}': ${setDifference(wanted, actual)}`);
      }
      // C13 variant hints (projected tools only), content must match the inventory
      if (projected) checkHints(node, level, (s) => add("C13", tool, s), path ? `${path}.` : "");
    }
    // C13 truth: what the inventory calls required is really required by the runtime
    if (projected) {
      for (const [variant, fields] of Object.entries(shape.variants)) {
        for (const [field, spec] of Object.entries(fields)) {
          if (spec === "required" && facts.requiredProbes.get(`${tool}|${variant}|${field}`) !== true)
            add("C13", tool, `inventory claim unproven: ${variant}.${field} required`);
        }
      }
    }
    // C9 no defaults anywhere in projected schemas
    if (projected) walkSchema(schema, (node, path) => { if ("default" in node) add("C9", tool, `default at '${path}'`); });
    // C14 output schema
    if (inventory.outputSchemaExempt?.includes(tool)) {
      if (entry.outputSchema !== undefined) add("C14", tool, "tool is exempt from the output schema but publishes one");
    } else if (entry.outputSchema?.type !== "object") add("C14", tool, "output schema missing or not an object");

    const body = Object.fromEntries(Object.entries(schema).filter(([key]) => key !== "$schema"));
    const validate = ajv.getValidator(body);
    for (const vector of vectors.filter((v) => v.tool === tool)) {
      const seen = facts.observations.get(vector.id);
      if (!seen) {
        add("C12", tool, `not executed: ${vector.id}`);
        continue;
      }
      const publication = validate(vector.args);
      const publishedAccepts = publication.valid;
      if (vector.expect === "accept") {
        // C5 no false rejection by the publication
        if (!publishedAccepts) add("C5", tool, `refused by publication: ${vector.id}: ${publication.errorMessage ?? ""}`);
        // C6 valid input reaches the bridge exactly once
        if (seen.requestCount !== 1 || seen.operation !== tool)
          add("C6", tool, `${vector.id}: requests=${seen.requestCount} operation=${seen.operation ?? "none"}`);
      } else {
        // C7 the two H8.1a tools deliver structured validation; other tools retain the SDK error.
        const structured = tool === "measure" || tool === "analyze_geometry" || tool === "select_elements" || tool === "tag_elements" || tool === "create_solid" || tool === "organize_objects" || tool === "create_sweep" || tool === "mesh_deform" || tool === "apply_transform" || tool === "mesh_construct" || tool === "mesh_cleanup" || tool === "manage_modifiers" || tool === "mesh_bevel" || tool === "edit_animation";
        const sdkPrefix = seen.text.startsWith("MCP error -32602");
        const validShape = structured ? geometryValidationError.safeParse(seen.structuredContent).success :
          !seen.hasStructuredContent && sdkPrefix;
        if (seen.reached) add("C7", tool, `reached bridge: ${vector.id}`);
        else if (!seen.isError || !validShape)
          add("C7", tool, `error shape: ${vector.id}: isError=${seen.isError} structuredContent=${seen.hasStructuredContent} sdkPrefix=${seen.text.startsWith("MCP error -32602")}`);
        if (!seen.reached && publishedAccepts) observedGaps.add(vector.id);
      }
      // C7 the original runtime schema remains the authority
      if (facts.originalVerdicts.get(vector.id) !== seen.reached)
        add("C7", tool, `differs from original schema: ${vector.id}: original=${String(facts.originalVerdicts.get(vector.id))} bridge=${seen.reached}`);
      // C15 defaults on the wire are unchanged
      if (vector.wire && !isDeepStrictEqual(seen.wire, vector.wire))
        add("C15", tool, `wire arguments: ${vector.id}: ${seen.wire ? keyDifferences(vector.wire, seen.wire) : "nothing sent"}`);
      // C15 the registered (projected) schema neither changes, adds nor removes input values
      const parsed = facts.projectionOutputs.get(vector.id);
      if (projected && vector.expect === "accept" && !isDeepStrictEqual(parsed, vector.args))
        add("C15", tool, `registered schema alters input: ${vector.id}: ${parsed === undefined ? "no output" : keyDifferences(vector.args, parsed)}`);
    }
  }

  // C8 gap register, both directions, with a documented runtime-only rule
  const ruleById = new Map(facts.rules.map((r) => [r.id, r]));
  const registered = new Map(facts.gaps.map((g) => [g.vector, g]));
  for (const id of observedGaps) if (!registered.has(id)) add("C8", byId.get(id)!.tool, `unregistered gap: ${id}`);
  for (const [id, { rule, c1Projection }] of registered) {
    const tool = byId.get(id)?.tool ?? id.split("/")[0]!;
    if (!observedGaps.has(id)) add("C8", tool, `stale register entry: ${id}`);
    const known = ruleById.get(rule);
    if (!known || (known.publishable && !c1Projection?.trim()) || byId.get(id)?.rule !== rule)
      add("C8", tool, `bad rule reference: ${id}`);
  }

  // C11 golden publication and golden runtime schemas
  const goldenTools = new Map(facts.golden.tools.map((t) => [t.name.replace(/^blender_/, ""), t]));
  for (const name of new Set([...goldenTools.keys(), ...published.keys()]))
    // JSON normalisation: absent and undefined members are the same on the wire.
    for (const d of differences(goldenTools.get(name), asJson(published.get(name)))) add("C11", name, `publication differs from golden at ${d}`);
  for (const name of new Set([...Object.keys(facts.golden.runtimeSchemas), ...Object.keys(facts.runtimeSchemas)]))
    for (const d of differences(facts.golden.runtimeSchemas[name], asJson(facts.runtimeSchemas[name])))
      add("C11", name, `runtime schema differs from golden at ${d}`);

  // C12 the reference data itself: complete, unique, isolated, frozen, not empty
  const ids = new Set<string>();
  const argsSeen = new Set<string>();
  for (const v of vectors) {
    if (ids.has(v.id)) add("C12", v.tool, `duplicate id: ${v.id}`);
    ids.add(v.id);
    if (!v.id.startsWith(`${v.tool}/`)) add("C12", v.tool, `id prefix: ${v.id}`);
    const key = `${v.tool}|${canonical(v.args)}`;
    if (argsSeen.has(key)) add("C12", v.tool, `duplicate arguments: ${v.id}`);
    argsSeen.add(key);
    if (v.expect === "reject") {
      const base = v.base ? byId.get(v.base) : undefined;
      if (!v.rule || !ruleById.has(v.rule)) add("C12", v.tool, `unknown rule: ${v.id}`);
      if (!base || base.expect !== "accept" || base.tool !== v.tool) add("C12", v.tool, `no accepted base: ${v.id}`);
      else if (!isDeepStrictEqual(topLevelDiff(base.args, v.args), sorted(v.changed ?? [])) || !v.changed?.length)
        add("C12", v.tool, `not field-isolated: ${v.id}`);
    }
    if (v.kind === "positive" && !v.wire) add("C12", v.tool, `positive without wire expectation: ${v.id}`);

    // Rule isolation. Claimed ONLY for vectors filed under a runtime-only rule, and proven here two ways.
    const violated = violatedRules(v.args, v.tool, inventory);
    if (v.expect === "accept") {
      if (violated.length) add("C12", v.tool, `accepted vector violates a runtime-only rule: ${v.id}: ${canonical(violated)}`);
      continue;
    }
    const filed = v.rule ? ruleById.get(v.rule) : undefined;
    if (!filed || filed.publishable) continue; // field-level rules: field isolation only, no rule isolation claimed
    // (a) exactly this runtime-only rule is violated, judged by predicates independent of the runtime
    if (!isDeepStrictEqual(violated, [filed.id]))
      add("C12", v.tool, `rule isolation: ${v.id}: expected only ${filed.id}, violated ${canonical(violated)}`);
    // (b) the runtime reports no field-level (publishable) complaint besides it
    // If the runtime accepts the vector there is nothing to attribute: that is a runtime defect, reported by C7.
    if (facts.originalVerdicts.get(v.id) === true) continue;
    const issues = facts.originalIssues.get(v.id) ?? [];
    if (!issues.length) add("C12", v.tool, `rule isolation: ${v.id}: no runtime issue recorded`);
    for (const issue of issues)
      if (!isRuntimeOnlyIssue(filed.id, v.changed ?? [], issue))
        add("C12", v.tool, `rule isolation: ${v.id}: additional field-level issue ${issue.code} at '${issue.path}'`);
  }
  for (const rule of facts.rules)
    if (!rule.publishable !== rule.id in PREDICATES) add("C12", rule.tool, `runtime-only rules and predicates disagree: ${rule.id}`);
  for (const id of Object.keys(PREDICATES)) if (!ruleById.has(id)) add("C12", "*", `predicate without rule: ${id}`);
  for (const [tool, shape] of Object.entries(inventory.tools)) {
    for (const variant of Object.keys(shape.variants))
      if (!vectors.some((v) => v.tool === tool && v.kind === "positive" && v.variant === variant)) add("C12", tool, `no positive: ${variant}`);
    for (const field of fieldsOf(shape))
      if (!vectors.some((v) => v.tool === tool && v.rule === "F-TYPE" && v.changed?.includes(field))) add("C12", tool, `no type vector: ${field}`);
    if (!vectors.some((v) => v.tool === tool && v.rule === "F-UNKNOWN")) add("C12", tool, "no unknown-field vector");
  }
  for (const rule of facts.rules) if (!vectors.some((v) => v.rule === rule.id)) add("C12", rule.tool, `rule without vector: ${rule.id}`);
  for (const limit of facts.limits) {
    const at = limit.accept ? byId.get(limit.accept) : undefined;
    const beyond = limit.reject ? byId.get(limit.reject) : undefined;
    if (limit.accept && at?.expect !== "accept") add("C12", limit.tool, `limit without accept vector: ${limit.id}`);
    if (limit.reject && beyond?.expect !== "reject") add("C12", limit.tool, `limit without reject vector: ${limit.id}`);
    if ((!limit.accept || !limit.reject) && !limit.note) add("C12", limit.tool, `one-sided limit without reason: ${limit.id}`);
  }
  // A limit entry only counts if its vectors really probe that bound at that path.
  for (const limit of facts.limits) {
    for (const side of ["accept", "reject"] as const) {
      const probe = limit[side] ? byId.get(limit[side]) : undefined;
      if (probe && !probesBound(limit, probe.args, side)) add("C12", limit.tool, `limit ${side} vector misses its bound: ${limit.id}`);
    }
  }
  if (!vectors.length || !facts.limits.length) add("C12", "*", "empty reference data");
  const counts: Record<string, number> = {};
  for (const v of vectors) counts[v.tool] = (counts[v.tool] ?? 0) + 1;
  for (const d of differences(facts.manifest.vectorCounts, counts)) add("C12", "*", `vector counts differ from manifest at ${d}`);
  for (const name of sorted(new Set([...Object.keys(facts.manifest.files), ...Object.keys(facts.fileHashes)])))
    if (facts.manifest.files[name] !== facts.fileHashes[name]) add("C12", "*", `reference file differs from manifest: ${name}`);

  return out;
};

/** One line per violation: the identity the mutation oracle compares. */
export const lines = (violations: Violation[]): string[] => sorted(violations.map((v) => `${v.rule} ${v.tool} | ${v.subject}`));

/** Unique "RULE tool" keys, only used for the coarse baseline prediction. */
export const summarise = (violations: Violation[]): string[] => sorted(new Set(violations.map((v) => `${v.rule} ${v.tool}`)));
