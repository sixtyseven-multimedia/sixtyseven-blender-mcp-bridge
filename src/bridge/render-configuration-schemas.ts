import { z } from "zod";

const int = (min: number, max: number) => z.number().int().min(min).max(max).optional();
const flag = z.boolean().optional();
const ids = ["expected_revision", "operation_id", "expected_session_id"];
export const configureRender = z.strictObject({
  action: z.enum(["get", "set"]),
  expected_revision: z.string().regex(/^[0-9a-f]{64}$/).optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  engine: z.enum(["EEVEE", "CYCLES", "WORKBENCH"]).optional(),
  view_transform: z.enum(["Standard", "AgX", "Khronos PBR Neutral", "Filmic", "ACES 1.3", "ACES 2.0", "Raw"]).optional(),
  look: z.string().min(1).max(80).refine(value => !value.includes("\0")).optional(),
  exposure: z.number().min(-10).max(10).optional(),
  gamma: z.number().min(0.1).max(5).optional(),
  film_transparent: flag,
  resolution_x: int(4, 16384),
  resolution_y: int(4, 16384),
  resolution_percentage: int(1, 200),
  cycles_samples: int(1, 4096),
  cycles_denoise: flag,
  cycles_max_bounces: int(0, 64),
  cycles_transmission_bounces: int(0, 64),
  cycles_transparent_bounces: int(0, 64),
  cycles_reflective_caustics: flag,
  cycles_refractive_caustics: flag,
  eevee_samples: int(1, 1024),
  eevee_raytracing: flag,
  eevee_shadows: flag,
  eevee_fast_gi: flag,
  eevee_fast_gi_method: z.enum(["AMBIENT_OCCLUSION_ONLY", "GLOBAL_ILLUMINATION"]).optional(),
  eevee_fast_gi_quality: z.number().min(0).max(1).optional()
}).superRefine((args, ctx) => {
  const keys = Object.keys(args);
  if (args.action === "get" ? keys.length !== 1 : keys.length < 5 || ids.some(id => !(id in args))) {
    ctx.addIssue({ code: "custom", path: ["action"], message: "Use get alone or set with revision, replay IDs and at least one setting." });
  }
});
