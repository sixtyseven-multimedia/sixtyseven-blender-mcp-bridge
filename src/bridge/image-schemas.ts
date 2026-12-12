import { z } from "zod";
import { materialNameSchema as name } from "./schemas.js";

const actions = {
  scan: { required: [], optional: ["relative_path", "offset", "limit"] },
  list: { required: [], optional: ["offset", "limit"] },
  get: { required: ["image_name"], optional: [] },
  import_file: { required: ["relative_path"], optional: ["image_name", "role"] },
  create_generated: { required: ["image_name", "width", "height"], optional: ["kind", "color", "float"] },
  set_colorspace: { required: ["image_name", "colorspace"], optional: [] },
  set_alpha_mode: { required: ["image_name", "alpha_mode"], optional: [] },
  rename: { required: ["image_name", "new_name"], optional: [] },
  pack: { required: ["image_name"], optional: [] },
  remove: { required: ["image_name"], optional: [] }
} as const;

export const manageImages = z.strictObject({
  action: z.enum(Object.keys(actions) as Array<keyof typeof actions>),
  image_name: name.optional(),
  new_name: name.optional(),
  relative_path: z.string().min(1).max(512).optional(),
  role: z.enum(["color", "data", "normal", "height", "mask", "hdri"]).optional(),
  kind: z.enum(["color", "uv_grid", "color_grid", "checker"]).optional(),
  colorspace: z.enum(["srgb", "non_color", "linear_rec709", "scene_linear"]).optional(),
  alpha_mode: z.enum(["STRAIGHT", "PREMUL", "CHANNEL_PACKED", "NONE"]).optional(),
  width: z.number().int().min(1).max(4096).optional(),
  height: z.number().int().min(1).max(4096).optional(),
  offset: z.number().int().min(0).max(256).optional(),
  limit: z.number().int().min(1).max(64).optional(),
  float: z.boolean().optional(),
  color: z.array(z.number().min(0).max(1)).length(4).optional()
}).superRefine((args, ctx) => {
  const shape = actions[args.action];
  const allowed = new Set<string>(["action", ...shape.required, ...shape.optional]);
  const reject = (path: string, message: string) => ctx.addIssue({ code: "custom", path: [path], message });
  for (const field of shape.required) {
    if (!(field in args)) reject(field, "Field is required for this image action.");
  }
  for (const field of Object.keys(args)) {
    if (!allowed.has(field)) reject(field, "Field is unavailable for this image action.");
  }
  if (args.color && args.kind && args.kind !== "color") reject("color", "Only a solid image accepts a color.");
});
