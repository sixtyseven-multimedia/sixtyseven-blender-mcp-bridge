import { z } from "zod";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { writeAnnotations, textFromObject, type ToolDefinition } from "./common.js";

const coordinate = z.number().min(-1_000_000).max(1_000_000);
const positive = z.number().min(0.00001).max(1_000_000);
const point = z.tuple([coordinate, coordinate]);
const outline = z.array(z.strictObject({ point, arc_deg: z.number().min(-179).max(179).default(0) })).min(3).max(256);
const base = {
  name: nameSchema.refine(value => Buffer.byteLength(value, "utf8") <= 63),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  expected_session_id: z.uuid(),
  location: vector3Schema.default([0, 0, 0]),
  shading: z.enum(["flat", "smooth"]).default("flat")
};
export const solidSchema = z.strictObject({
  ...base,
  solid: z.discriminatedUnion("kind", [
    z.strictObject({ kind: z.literal("extrude_outline"), outline, holes: z.array(outline).max(16).default([]),
      height: positive, max_chord_error: z.number().min(0.00001).max(1).default(0.001),
      hole_pattern: z.strictObject({
        origin: point, spacing: z.tuple([positive, positive]),
        rows: z.number().int().min(1).max(8), columns: z.number().int().min(1).max(8),
        radius: positive, segments: z.number().int().min(8).max(64).default(24)
      }).optional()
    }),
    z.strictObject({ kind: z.literal("revolve"),
      profile: z.array(z.tuple([z.number().min(0).max(1_000_000), coordinate])).min(2).max(256),
      segments: z.number().int().min(8).max(256).default(64), close_profile: z.boolean().default(false),
      caps: z.boolean().optional(), radial_modulation: z.strictObject({
        amplitude: z.number().min(0).max(0.9), cycles: z.number().int().min(1).max(32),
        phase_deg: z.number().min(-360).max(360).default(0)
      }).optional()
    }),
    z.strictObject({ kind: z.literal("rounded_box"), size: z.tuple([positive, positive, positive]),
      radius: z.number().min(0).max(500_000).default(0), segments: z.number().int().min(1).max(32).default(6),
      wall_thickness: z.number().min(0.00001).max(500_000).optional()
    })
  ])
});

export const solidTool: ToolDefinition = {
  name: "blender_create_solid",
  operation: "create_solid",
  title: "Create a modeled solid",
  description: "Create a mesh from an extruded outline with holes, a revolved radius-height profile, or a rounded box. Outline arcs and curved surfaces are tessellated. Use caps or a closed profile for a closed revolution. A hollow rounded box has a separate inward-oriented cavity shell.",
  inputSchema: solidSchema,
  outputSchema: commonOutputSchema,
  annotations: writeAnnotations,
  readOnly: false,
  text: result => textFromObject("Created solid", result)
};
