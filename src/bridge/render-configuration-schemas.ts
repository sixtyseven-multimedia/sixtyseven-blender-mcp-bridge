import { z } from "zod";

const boundedNumber = (min: number, max: number) => z.number().min(min).max(max);
const int = (min: number, max: number) => z.number().int().min(min).max(max).optional();
const flag = z.boolean().optional();
const ids = ["expected_revision", "operation_id", "expected_session_id"];
export const configureRender = z.strictObject({
  action: z.enum(["get", "set"]),
  expected_revision: z.string().regex(/^[0-9a-f]{64}$/).optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  volumetric_tile_size: z.enum(["1","2","4","8","16"]).optional(),
  volumetric_samples: z.number().int().min(1).max(256).optional(),
  volumetric_distribution: boundedNumber(0, 1).optional(),
  volumetric_ray_depth: z.number().int().min(1).max(16).optional(),
  volumetric_start: boundedNumber(0.001, 10000).optional(),
  volumetric_end: boundedNumber(0.001, 100000).optional(),
  use_volume_custom_range: z.boolean().optional(),
  volumetric_light_clamp: boundedNumber(0, 100000).optional(),
  use_volumetric_shadows: z.boolean().optional(),
  volumetric_shadow_samples: z.number().int().min(1).max(128).optional(),
  shadow_ray_count: z.number().int().min(1).max(4).optional(),
  shadow_step_count: z.number().int().min(1).max(16).optional(),
  light_threshold: boundedNumber(0, 1).optional(),
  dof_max_size: boundedNumber(0, 2000).optional(),
  dof_jitter: z.boolean().optional(),
  dof_overblur: boundedNumber(0, 100).optional(),
  diffuse_bounces: z.number().int().min(0).max(64).optional(),
  glossy_bounces: z.number().int().min(0).max(64).optional(),
  volume_bounces: z.number().int().min(0).max(64).optional(),
  use_light_tree: z.boolean().optional(),
  sample_clamp_direct: boundedNumber(0, 100000).optional(),
  sample_clamp_indirect: boundedNumber(0, 100000).optional(),
  denoiser: z.enum(["OPENIMAGEDENOISE","OPTIX"]).optional(),
  volume_step_rate: boundedNumber(0.01, 100).optional(),
  volume_max_steps: z.number().int().min(1).max(65536).optional(),
  dither_intensity: boundedNumber(0, 2).optional(),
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
