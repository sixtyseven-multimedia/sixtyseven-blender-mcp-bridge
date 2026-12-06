import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ROOT } from "./data.js";
import type { Expectation } from "./oracle.js";

const projection = "src/tools/input-publication.ts";
const registration = "src/tools/register-tools.ts";

// Each edit is applied to an isolated copy. The expected report is fixed before the source runs.
export const s2Edits = [
  {
    id: "SM-P1", file: projection,
    find: "if (!requiredEverywhere) field = field.optional();",
    replace: `const fallback = uses.find((use) => typeof use.usage === "object")?.usage;
    if (typeof fallback === "object") field = field.default(fallback.default);
    else if (!requiredEverywhere) field = field.optional();`
  },
  {
    id: "SM-P2", file: projection,
    find: "const result = schema.safeParse(value);",
    replace: "const result = z.unknown().safeParse(value);"
  },
  {
    id: "SM-P3", file: projection,
    find: 'uses.length === variants.length && uses.every(({ usage }) => usage === "required")',
    replace: 'uses.some(({ usage }) => usage === "required")'
  },
  {
    id: "SM-P4", file: projection,
    find: "[originalDescription, fieldNote(path, name), ...hint]",
    replace: "[originalDescription, fieldNote(path, name)]"
  },
  {
    id: "SM-P5", file: projection,
    find: "Object.fromEntries(uses.map(({ variant, usage }) => [variant, usage]))",
    replace: 'Object.fromEntries(values.map((variant) => [variant, uses.find((use) => use.variant === variant)?.usage ?? "optional"]))'
  },
  {
    id: "SM-P6", file: projection,
    find: "if (!fields.every((other) => isDeepStrictEqual(constraints(field), constraints(other)))) unsupported(fieldPath);",
    replace: "if (!fields.every((other) => isDeepStrictEqual(constraints(field), constraints(other)))) field = z.union(fields);"
  },
  {
    id: "SM-P7", file: projection,
    find: "if (!(schema instanceof z.ZodObject)) return unsupported(tool);",
    replace: "if (!(schema instanceof z.ZodObject)) return z.strictObject({});"
  },
  {
    id: "SM-P8", file: registration,
    find: "inputSchema: inputForRegistration(definition.inputSchema, definition.name),",
    replace: `inputSchema: (() => {
          try { return inputForRegistration(definition.inputSchema, definition.name); }
          catch { return definition.inputSchema; }
        })(),`
  },
  {
    id: "SM-P8b", file: "src/stdio-server.ts",
    find: 'const text = error instanceof Error ? error.message : "";',
    replace: `const { McpServer } = await import("@modelcontextprotocol/sdk/server/mcp.js");
    const { StdioServerTransport } = await import("@modelcontextprotocol/sdk/server/stdio.js");
    const premature = new McpServer({ name: "premature", version: "1" });
    await premature.connect(new StdioServerTransport(io.stdin, io.stdout));
    await premature.close();
    const text = error instanceof Error ? error.message : "";`
  },
  {
    id: "SM-P9", file: projection,
    find: "if (schema instanceof z.ZodDiscriminatedUnion) return projectUnion(schema, path);",
    replace: "if (schema instanceof z.ZodDiscriminatedUnion) return schema;"
  },
  {
    id: "SM-P10", file: projection,
    find: "return z.strictObject(Object.fromEntries(entries));",
    replace: "return z.object(Object.fromEntries(entries));"
  },
  {
    id: "SM-P11", file: projection,
    find: "const projected = schema instanceof z.ZodObject ? projectObject(schema, tool) :",
    replace: "void schema._zod;\n  const projected = schema instanceof z.ZodObject ? projectObject(schema, tool) :"
  },
  {
    id: "SM-P12", file: projection,
    find: "if (!fields.every((other) => isDeepStrictEqual(constraints(field), constraints(other)))) unsupported(fieldPath);",
    replace: "// In a conflict retain the first variant's constraints."
  },
  ...Object.entries({
    oneOf: [{}], anyOf: [{}], allOf: [{}], not: { type: "null" }, if: {}, then: {}, else: {},
    $ref: "#/properties/width/definitions/neutral",
    $dynamicRef: "#/properties/width/definitions/neutral"
  }).map(([keyword, value]) => ({
    id: `SM-P13 ${keyword}`, file: projection,
    find: "return [name, description ? field.describe(description) : field] as const;",
    replace: `const published = description ? field.describe(description) : field;
    return [name, path === "blender_add_modifier" && name === "width"
      ? published.meta(${JSON.stringify({ description: null, [keyword]: value,
        ...(keyword.endsWith("Ref") || keyword === "$ref" ? { definitions: { neutral: {} } } : {}) }).replace('"description":null', '"description":description')})
      : published] as const;`
  }))
];

export const s2Mutations = () => {
  const expected = JSON.parse(readFileSync(join(ROOT, "tests", "contract", "s2-expectations.json"), "utf8")) as Record<string, Expectation>;
  if (Object.keys(expected).length !== s2Edits.length || s2Edits.some(({ id }) => !expected[id]?.appears.length)) {
    throw new Error("Missing exact S2 mutation expectations");
  }
  return s2Edits.map((edit) => ({ ...edit, expected: expected[edit.id]! }));
};
