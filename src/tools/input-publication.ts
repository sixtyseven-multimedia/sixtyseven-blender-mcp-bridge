import { isDeepStrictEqual } from "node:util";
import { z } from "zod";

type Usage = "required" | "optional" | { default: unknown };

const jsonSchema = (schema: z.ZodType) => z.toJSONSchema(schema, { io: "input", target: "draft-7" });

const unsupported = (path: string): never => {
  throw new Error(`Unsupported input schema at ${path}`);
};

/** Rebuild the public constraints; custom predicates stay in the original union. */
const projectField = (schema: z.ZodType, path: string): z.ZodType => {
  if (schema instanceof z.ZodDiscriminatedUnion) return projectUnion(schema, path);

  const { $schema: _dialect, description: _description, ...shape } = jsonSchema(schema);
  const only = (...names: string[]) => {
    if (Object.keys(shape).some((key) => key !== "type" && !names.includes(key))) unsupported(path);
  };
  if (schema instanceof z.ZodString) {
    only("minLength", "maxLength", "pattern");
    let field = z.string();
    if (typeof shape.minLength === "number") field = field.min(shape.minLength);
    if (typeof shape.maxLength === "number") field = field.max(shape.maxLength);
    // Keep the original regexp (JSON Schema carries its source but not flags).
    return typeof shape.pattern === "string" ? schema : field;
  }
  if (schema instanceof z.ZodNumber) {
    only("minimum", "maximum");
    let field = shape.type === "integer" ? z.number().int() : z.number();
    if (typeof shape.minimum === "number") field = field.min(shape.minimum);
    if (typeof shape.maximum === "number") field = field.max(shape.maximum);
    return field;
  }
  if (schema instanceof z.ZodBoolean) {
    only();
    return z.boolean();
  }
  if (schema instanceof z.ZodEnum) {
    only("enum");
    if (schema.options.some((value) => typeof value !== "string")) return unsupported(path);
    return z.enum(schema.options as string[]);
  }
  if (schema instanceof z.ZodArray) {
    only("items", "minItems", "maxItems");
    let field = z.array(projectField(schema.element as z.ZodType, `${path}[]`));
    if (typeof shape.minItems === "number") field = field.min(shape.minItems);
    if (typeof shape.maxItems === "number") field = field.max(shape.maxItems);
    return field;
  }
  return unsupported(path);
};

const readField = (schema: z.ZodType): { inner: z.ZodType; usage: Usage } => {
  let inner = schema;
  while (inner instanceof z.ZodOptional || inner instanceof z.ZodDefault) {
    inner = inner.unwrap() as z.ZodType;
  }
  if (inner === schema) return { inner, usage: "required" };
  const omitted = schema.parse(undefined);
  return { inner, usage: omitted === undefined ? "optional" : { default: omitted } };
};

const literalValue = (schema: unknown): string | undefined => {
  if (!(schema instanceof z.ZodLiteral) || schema.values.size !== 1) return undefined;
  const [value] = schema.values;
  return typeof value === "string" ? value : undefined;
};

const fieldNote = (path: string, name: string) => {
  if (name === "selection") {
    return "Select vertices for translate/smooth, edges for bevel/subdivide, or faces for extrude/inset. Omit for bisect and recalculate_normals.";
  }
  if (path.endsWith(".selection") && name === "indices") {
    return "Use unique indices for mode indices. Omit for mode all.";
  }
  return undefined;
};

const projectUnion = (union: z.ZodDiscriminatedUnion, path: string): z.ZodObject => {
  const variants = union.options.map((option) => {
    if (!(option instanceof z.ZodObject) || jsonSchema(option).additionalProperties !== false) {
      return unsupported(path);
    }
    return option.shape as z.ZodRawShape;
  });
  const first = variants[0] ?? unsupported(path);
  const tags = Object.keys(first).filter((key) => variants.every((variant) => literalValue(variant[key]) !== undefined));
  const tag = tags.length === 1 ? tags[0]! : unsupported(path);
  const values = variants.map((variant) => literalValue(variant[tag])!);
  if (new Set(values).size !== values.length) unsupported(path);

  const entries = [...new Set(variants.flatMap(Object.keys))].map((name) => {
    if (name === tag) return [name, z.enum(values)] as const;
    const uses = variants.flatMap((variant, index) => {
      const source = variant[name];
      return source ? [{ variant: values[index]!, ...readField(source as z.ZodType) }] : [];
    });
    const fieldPath = `${path}.${name}`;
    const fields = uses.map(({ inner }) => projectField(inner, fieldPath));
    let field = fields[0] ?? unsupported(fieldPath);
    const constraints = (value: z.ZodType) => {
      const { description: _description, ...rest } = jsonSchema(value);
      return rest;
    };
    if (!fields.every((other) => isDeepStrictEqual(constraints(field), constraints(other)))) unsupported(fieldPath);

    const requiredEverywhere = uses.length === variants.length && uses.every(({ usage }) => usage === "required");
    if (!requiredEverywhere) field = field.optional();
    const usage = Object.fromEntries(uses.map(({ variant, usage }) => [variant, usage]));
    const needsHint = uses.length !== variants.length ||
      uses.some((use) => typeof use.usage === "object" || use.usage !== uses[0]?.usage);
    const originalDescription = uses[0]?.inner.description;
    const hint = needsHint ? [
      ...uses.map(({ variant, usage }) =>
        `${variant}: ${typeof usage === "object" ? `optional, default ${JSON.stringify(usage.default)}` : usage}.`),
      ...(uses.length === variants.length ? [] : ["Omit for other variants."]),
      `Variants(${tag}): ${JSON.stringify(usage)}`
    ] : [];
    const description = [originalDescription, fieldNote(path, name), ...hint].filter(Boolean).join(" ");
    return [name, description ? field.describe(description) : field] as const;
  });
  return z.strictObject(Object.fromEntries(entries));
};

export const inputForRegistration = (schema: z.ZodType, tool: string): z.ZodType => {
  if (schema instanceof z.ZodObject) {
    if (Object.keys(schema.shape).length === 0 && tool !== "blender_get_status") unsupported(tool);
    return schema;
  }
  if (!(schema instanceof z.ZodDiscriminatedUnion)) return unsupported(tool);
  return projectUnion(schema, tool).superRefine((value, context) => {
    const result = schema.safeParse(value);
    if (!result.success) {
      for (const issue of result.error.issues) context.addIssue({ ...issue });
    }
  });
};
