import { z } from "zod";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { textFromObject, writeAnnotations, type ToolDefinition } from "./common.js";

const revision = z.string().regex(/^[0-9a-f]{64}$/);

export const transformSchema = z.strictObject({
  name: nameSchema,
  new_name: nameSchema.optional(),
  retire_source: z.boolean().default(false),
  expected_mesh_revision: revision,
  expected_object_revision: revision,
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  expected_session_id: z.uuid(),
  apply_location: z.boolean().default(false),
  apply_rotation: z.boolean().default(false),
  apply_scale: z.boolean().default(false),
  origin_mode: z.enum(["keep", "bounds_center", "point"]).default("keep"),
  origin_point: vector3Schema.optional(),
  write_mode: z.literal("new_object").default("new_object")
}).superRefine((value, ctx) => {
  if ((value.origin_mode === "point") !== (value.origin_point !== undefined)) {
    ctx.addIssue({ code: "custom", path: ["origin_point"], message: "Supply a world origin only in point mode." });
  }
  if (value.origin_mode === "keep" && !value.apply_location && !value.apply_rotation && !value.apply_scale) {
    ctx.addIssue({ code: "custom", message: "Choose an origin change or a transform component." });
  }
  if (value.origin_mode !== "keep" && value.apply_location) {
    ctx.addIssue({ code: "custom", path: ["apply_location"], message: "Choose an origin change or apply_location." });
  }
});

export const transformTool: ToolDefinition = {
  name: "blender_apply_transform",
  title: "Bake transforms into a new mesh object",
  description: "Apply selected location, rotation and scale components or move the origin to bounds center or a world point. Preserves vertex world positions and leaves source children in place. Requires a single-user mesh without modifiers.",
  operation: "apply_transform",
  inputSchema: transformSchema,
  outputSchema: commonOutputSchema,
  annotations: writeAnnotations,
  readOnly: false,
  text: result => textFromObject("Applied transform to mesh variant", result)
};
