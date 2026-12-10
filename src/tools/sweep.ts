import { z } from "zod";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { writeAnnotations, textFromObject, type ToolDefinition } from "./common.js";

const length = z.number().min(0.00001).max(1_000_000);
const coordinate = z.number().min(-1_000_000).max(1_000_000);
const outline = z.array(z.strictObject({
  point: z.tuple([coordinate, coordinate]), arc_deg: z.number().min(-179).max(179).default(0)
})).min(3).max(256);
const station = z.strictObject({
  at: z.number().min(0).max(1), scale: z.number().min(0.0001).max(100).default(1),
  twist_deg: z.number().min(-3600).max(3600).default(0)
});
const curve = z.strictObject({ kind: z.literal("curve_object"), name: nameSchema });
export const sweepSchema = z.strictObject({
  name: nameSchema.refine(value => Buffer.byteLength(value, "utf8") <= 63),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  expected_session_id: z.uuid(),
  path: z.discriminatedUnion("kind", [
    curve,
    z.strictObject({ kind: z.literal("points"), points: z.array(vector3Schema).min(2).max(2048) }),
    z.strictObject({ kind: z.literal("helix"), radius: length, pitch: coordinate, turns: z.number().min(0.001).max(100) })
  ]),
  profile: z.discriminatedUnion("kind", [
    curve,
    z.strictObject({ kind: z.literal("circle"), radius: length }),
    z.strictObject({ kind: z.literal("rounded_rect"), size: z.tuple([length, length]),
      radius: coordinate.min(0).default(0) }),
    z.strictObject({ kind: z.literal("polygon"), outline, holes: z.array(outline).max(16).default([]) })
  ]),
  max_chord_error: z.number().min(0.00001).max(1).default(0.001),
  closed: z.boolean().default(false), caps: z.boolean().optional(),
  join: z.enum(["miter", "round"]).default("miter"), round_radius: length.optional(),
  miter_limit: z.number().min(1).max(10).default(4),
  stations: z.array(station).min(1).max(16).optional(),
  up: vector3Schema.optional(), location: vector3Schema.default([0, 0, 0]),
  shading: z.enum(["flat", "smooth"]).default("smooth")
});

export const sweepTool: ToolDefinition = {
  name: "blender_create_sweep",
  operation: "create_sweep",
  title: "Sweep a modeled profile along a path",
  description: "Transport a circle, rounded rectangle, outline with holes or planar curve along points, a helix or a poly/Bezier curve. Supports miter or round joins, scale and twist stations, and end caps. Limits bound path sampling and geometry; check tight turns for overlap.",
  inputSchema: sweepSchema,
  outputSchema: commonOutputSchema,
  annotations: writeAnnotations,
  readOnly: false,
  text: result => textFromObject("Created sweep", result)
};
