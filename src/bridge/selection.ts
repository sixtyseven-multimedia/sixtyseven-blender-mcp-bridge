import { z } from "zod";

const coordinate = z.number().min(-1_000_000).max(1_000_000);
const vector = z.tuple([coordinate, coordinate, coordinate]);
const index = z.number().int().nonnegative();
const axis = z.enum(["+x", "-x", "+y", "-y", "+z", "-z"]);
const revision = z.string().regex(/^[0-9a-f]{64}$/);
export const selectionDomain = z.enum(["vertices", "edges", "faces"]);
export const tagName = z.string().regex(/^[a-z0-9_]{1,32}$/);

const directionFields = {
  axis: axis.optional(),
  vector: vector.optional(),
  within_deg: z.number().min(0).max(90).default(20)
};
const directionVector = (value: { axis?: string | undefined; vector?: number[] | undefined }) =>
  (value.axis !== undefined) !== (value.vector !== undefined)
  && (value.vector === undefined || Math.hypot(...value.vector) > 0);

const region = z.discriminatedUnion("by", [
  z.strictObject({ by: z.literal("direction"), ...directionFields }).refine(directionVector),
  z.strictObject({ by: z.literal("tag"), name: tagName })
]);

const publicCriteria = [
  z.strictObject({ by: z.literal("everything") }),
  z.strictObject({ by: z.literal("indices"), indices: z.array(index).max(262144).meta({ uniqueItems: true }),
    mesh_revision: revision.optional() }).refine(value => new Set(value.indices).size === value.indices.length),
  z.strictObject({ by: z.literal("tag"), name: tagName }),
  z.strictObject({ by: z.literal("box"), min: vector, max: vector,
    anchor: z.enum(["center", "all_vertices", "any_vertex"]).default("center") })
    .refine(value => value.min.every((component, i) => component <= value.max[i]!)),
  z.strictObject({ by: z.literal("direction"), ...directionFields,
    edge_relation: z.enum(["parallel", "perpendicular"]).optional() }).refine(directionVector),
  z.strictObject({ by: z.literal("extreme"), axis, side: z.enum(["min", "max"]),
    within: z.number().min(0).max(1_000_000).optional(), within_rel: z.number().min(0).max(1_000_000).optional(),
    scope: z.enum(["object", "component"]).default("object") })
    .refine(value => value.within === undefined || value.within_rel === undefined),
  z.strictObject({ by: z.literal("dihedral"), min_deg: z.number().min(0).max(180), max_deg: z.number().min(0).max(180),
    convexity: z.enum(["any", "convex", "concave"]).default("any") })
    .refine(value => value.min_deg <= value.max_deg),
  z.strictObject({ by: z.literal("rim"), of: region, ring: z.enum(["all", "outer", "inner"]).default("all") }),
  z.strictObject({ by: z.literal("material"), slot_index: index }),
  z.strictObject({ by: z.literal("boundary") }),
  z.strictObject({ by: z.literal("non_manifold") }),
  z.strictObject({ by: z.literal("valence"), min: index, max: index }).refine(value => value.min <= value.max),
  z.strictObject({ by: z.literal("loop"), seed: index }),
  z.strictObject({ by: z.literal("ring"), seed: index }),
  z.strictObject({ by: z.literal("linked"), seed: index, limit_deg: z.number().min(0).max(180).optional() }),
  z.strictObject({ by: z.literal("radius"), center: vector, radius: z.number().min(0).max(1_000_000) })
] as const;

export const criterionSchema = z.discriminatedUnion("by", [
  ...publicCriteria,
  z.strictObject({ by: z.literal("role"), step_id: z.string().regex(/^[A-Za-z0-9_-]{1,32}$/),
    role: z.enum(["cap", "side", "rim_edges", "inner", "ring", "new_faces", "boundary_edges",
      "new_edges", "new_vertices", "end", "affected"]) })
]);

export const selectionSchema = z.strictObject({
  domain: selectionDomain,
  space: z.enum(["object", "world"]).default("object"),
  combine: z.enum(["all", "any"]).default("all"),
  criteria: z.array(criterionSchema).min(1).max(8),
  grow: z.number().int().min(0).max(32).default(0),
  invert: z.boolean().default(false),
  expected_count: z.strictObject({ min: index, max: index }).refine(value => value.min <= value.max).optional()
});

export const publicSelectionSchema = selectionSchema.extend({
  criteria: z.array(z.discriminatedUnion("by", publicCriteria)).min(1).max(8)
});
