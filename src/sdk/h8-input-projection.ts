import { isDeepStrictEqual } from "node:util";

type Schema = Record<string, unknown>;

const projectedTools = new Set([
  "blender_edit_animation", "blender_analyze_geometry", "blender_measure", "blender_select_elements", "blender_tag_elements",
  "blender_create_solid", "blender_organize_objects", "blender_create_sweep", "blender_mesh_deform",
  "blender_mesh_construct", "blender_mesh_cleanup", "blender_manage_modifiers", "blender_mesh_bevel"
]);

const record = (value: unknown): Schema => {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("Expected an object schema");
  return value as Schema;
};

const fields = (schema: Schema) => schema.properties === undefined ? {} : record(schema.properties);
const required = (schema: Schema) => Array.isArray(schema.required) ? schema.required as string[] : [];

// This is an over-approximation for discovery. The original handler still parses the raw arguments.
const mergeBranches = (branches: Schema[]): Schema => {
  const first = branches[0];
  if (!first) throw new Error("Expected a non-empty schema union");
  if (branches.every(branch => isDeepStrictEqual(branch, first))) return first;
  if (branches.every(branch => branch.type === "object")) {
    const groups = new Map<string, Schema[]>();
    for (const branch of branches) {
      for (const [name, field] of Object.entries(fields(branch))) {
        const group = groups.get(name) ?? [];
        group.push(record(field));
        groups.set(name, group);
      }
    }
    const commonRequired = required(first).filter(name => branches.every(branch => required(branch).includes(name)));
    const properties = Object.fromEntries([...groups].map(([name, schemas]) => [name, mergeBranches(schemas)]));
    const discriminators = commonRequired.filter(name => branches.every(branch => {
      const field = record(fields(branch)[name]);
      return Array.isArray(field.enum) && field.enum.length === 1 && typeof field.enum[0] === "string";
    }));
    const discriminator = discriminators.find(name =>
      new Set(branches.map(branch => (record(fields(branch)[name]).enum as string[])[0])).size === branches.length);
    const description = discriminator && variantHint(discriminator, branches, commonRequired);
    return {
      type: "object", properties,
      ...(branches.every(branch => branch.additionalProperties === false) && { additionalProperties: false }),
      ...(commonRequired.length > 0 && { required: commonRequired }),
      ...(description && { description })
    };
  }
  const types = [...new Set(branches.flatMap(branch => Array.isArray(branch.type) ? branch.type as string[] :
    typeof branch.type === "string" ? [branch.type] : []))];
  if (branches.some(branch => branch.type === undefined)) return {};
  const type = types.length === 1 ? types[0] : types;
  if (branches.every(branch => Array.isArray(branch.enum))) {
    return { type, enum: [...new Set(branches.flatMap(branch => branch.enum as unknown[]))] };
  }
  if (type === "array" && branches.every(branch => branch.items !== undefined)) {
    return { type, items: mergeBranches(branches.map(branch => record(branch.items))) };
  }
  return { type };
};

function variantHint(discriminator: string, branches: Schema[], commonRequired: string[]): string {
  const combinations = branches.map(branch => {
    const properties = fields(branch);
    const label = (record(properties[discriminator]).enum as string[])[0];
    const branchRequired = required(branch);
    const names = Object.keys(properties).filter(name => !commonRequired.includes(name));
    const needed = names.filter(name => branchRequired.includes(name));
    const optional = names.filter(name => !branchRequired.includes(name));
    return `${label}: ${[needed.length && needed.join(","), optional.length && `optional ${optional.join(",")}`].filter(Boolean).join("; ") || "no extra fields"}`;
  });
  return `Variants(${discriminator}): ${combinations.join(" | ")}.`;
}

function project(schema: Schema): Schema {
  const result: Schema = {};
  for (const [key, value] of Object.entries(schema)) {
    switch (key) {
      case "oneOf":
      case "anyOf":
      case "uniqueItems":
      case "additionalItems":
      case "exclusiveMinimum":
        break;
      case "properties":
        result.properties = Object.fromEntries(Object.entries(record(value)).map(([name, field]) => [name, project(record(field))]));
        break;
      case "items":
        result.items = Array.isArray(value) ? mergeBranches(value.map(v => project(record(v)))) : project(record(value));
        break;
      case "const":
        result.enum = [value];
        break;
      default:
        result[key] = value;
    }
  }
  if (typeof schema.exclusiveMinimum === "number") {
    result.minimum = Math.max(typeof result.minimum === "number" ? result.minimum : -Infinity, schema.exclusiveMinimum);
  }
  const branches = schema.oneOf ?? schema.anyOf;
  return Array.isArray(branches) ? { ...result, ...mergeBranches(branches.map(branch => project(record(branch)))) } : result;
}

export function publishH8Input(tool: string, schema: Schema): Schema {
  return projectedTools.has(tool) ? project(schema) : schema;
}
