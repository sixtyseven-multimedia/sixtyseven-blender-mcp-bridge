import { z } from "zod";
import { objectNameSchema, vector3Schema } from "./schemas.js";

const common = {
  name: objectNameSchema.refine(value => Buffer.byteLength(value, "utf8") <= 63),
  location: vector3Schema.default([0, 0, 0]),
  resolution: z.number().int().min(1).max(16).default(8),
  extrude: z.number().min(0).max(1).default(0),
  bevel_depth: z.number().min(0).max(0.5).default(0),
  bevel_resolution: z.number().int().min(0).max(6).default(2)
};
const width = z.number().min(0.001).max(10);
const validBevel = (value: { bevel_depth: number; extrude: number }) =>
  value.bevel_depth <= value.extrude / 2;

export const createText = z.strictObject({
  ...common,
  text: z.string().min(1).max(128).refine(value =>
    [...value.normalize("NFC")].length <= 64 && value.trim().length > 0),
  font: z.string().min(1).max(512).default("builtin"),
  size: width.default(1),
  fit_width: width.optional(),
  align_x: z.enum(["LEFT", "CENTER", "RIGHT"]).default("LEFT"),
  align_y: z.enum(["BASELINE", "TOP", "CENTER", "BOTTOM"]).default("BASELINE"),
  character_spacing: z.number().min(0.5).max(3).default(1),
  word_spacing: z.number().min(0.5).max(3).default(1),
  line_spacing: z.number().min(0.5).max(3).default(1),
  shear: z.number().min(-1).max(1).default(0),
  result: z.enum(["curve", "mesh"]).default("mesh")
}).refine(validBevel);
export const importSvg = z.strictObject({
  ...common,
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  path: z.string().min(1).max(512).optional(),
  svg_content: z.string().min(1).max(524288).refine(value =>
    Buffer.byteLength(value) <= 524288 && !/[\p{Cc}\p{Cs}]/u.test(value.replace(/[\t\n\r]/g, ""))).optional(),
  target_width: width.optional(),
  units: z.enum(["mm", "cm", "m", "px"]).optional(),
  dpi: z.number().min(36).max(600).default(96),
  mode: z.enum(["curves", "mesh"]).default("curves"),
  join: z.boolean().default(true)
}).refine(validBevel).refine(v => !!v.operation_id === !!v.expected_session_id)
  .refine(v => (v.path === undefined) !== (v.svg_content === undefined));
