import { z } from "zod";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { readOnlyAnnotations, textFromObject, type ToolDefinition } from "./common.js";

const name = nameSchema;
const targetList = (max: number) => z.array(name).min(1).max(max)
  .refine(names => new Set(names).size === names.length, "Targets must be unique.")
  .meta({ uniqueItems: true });
const endpoint = z.union([z.strictObject({ object: name }), z.strictObject({ point: vector3Schema })]);
const query = {
  id: z.string().regex(/^[A-Za-z0-9_-]{1,32}$/),
  geometry: z.enum(["evaluated", "base"]).default("evaluated")
};
const tolerance = z.number().min(1e-6).max(0.1).default(1e-5);
const maxDistance = z.number().positive().max(2_000_000).optional();

const queries = z.array(z.discriminatedUnion("type", [
  z.strictObject({ ...query, type: z.literal("bounds"), targets: targetList(16),
    frame: z.enum(["world", "object_axes"]).default("world") }),
  z.strictObject({ ...query, type: z.literal("distance"), a: endpoint, b: endpoint, tolerance }),
  z.strictObject({ ...query, type: z.literal("raycast"), targets: targetList(8),
    origin: vector3Schema, direction: vector3Schema, max_distance: maxDistance,
    mode: z.enum(["first", "all"]).default("first"), max_hits: z.number().int().min(1).max(16).default(16) }),
  z.strictObject({ ...query, type: z.literal("closest_point"), target: name, point: vector3Schema,
    max_distance: maxDistance }),
  z.strictObject({ ...query, type: z.literal("intersects"), a: name, b: name, tolerance }),
  z.strictObject({ ...query, type: z.literal("element_stats"), target: name })
])).min(1).max(16).refine(items => new Set(items.map(item => item.id)).size === items.length,
  "Query IDs must be unique.");

const queryType = z.enum(["bounds", "distance", "raycast", "closest_point", "intersects", "element_stats"]);
const row = { id: query.id, type: queryType };
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const measurement = z.strictObject({
  space: z.literal("world"),
  unit_scale: z.number().positive(),
  decimals: z.literal(6),
  revisions: z.record(z.string(), z.strictObject({
    object_revision: hash,
    evaluation_revision: hash.nullable()
  })),
  results: z.array(z.discriminatedUnion("ok", [
    z.strictObject({ ...row, ok: z.literal(true), result: z.record(z.string(), z.unknown()) }),
    z.strictObject({ ...row, ok: z.literal(false), error: z.strictObject({
      code: z.enum(["OBJECT_NOT_FOUND", "UNSUPPORTED_OBJECT_TYPE", "INVALID_ARGUMENT", "GEOMETRY_REJECTED",
        "EVALUATION_UNAVAILABLE", "BUDGET_EXCEEDED", "REVISION_CONFLICT", "INTERNAL_ERROR"]),
      message: z.string().max(200)
    }) })
  ])).min(1).max(16)
});

export const measureTool: ToolDefinition = {
  name: "blender_measure",
  operation: "measure",
  title: "Measure mesh geometry",
  description: "Run up to 16 read-only mesh queries in world space. Query types: bounds, distance, raycast, closest_point, intersects, element_stats. Uses evaluated geometry by default. Each query reports its own result or error. Use geometry: evaluated (default) or base. Lengths use Blender units; unit_scale states the scene scale. Open or unsupported multi-shell meshes cannot establish inside/outside or volume_overlap: no. volume_overlap: no is proven for the supported mesh cases; not_excluded/contact does not prove freedom from overlap. Coplanar overlap and touching can be reported as contact.",
  inputSchema: z.strictObject({ queries }),
  outputSchema: commonOutputSchema.extend({ result: measurement.optional() }),
  annotations: readOnlyAnnotations,
  readOnly: true,
  text: result => textFromObject("Measurements", result)
};
