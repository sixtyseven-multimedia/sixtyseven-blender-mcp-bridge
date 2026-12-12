import { z } from "zod";

const name = z.string().min(1).max(63).refine(v => !v.includes("\0") && Buffer.byteLength(v) <= 63);
const names = z.array(name).min(1).max(32).refine(items => new Set(items).size === items.length);
const boundedNumber = (min: number, max: number) => z.number().min(min).max(max);
const vec = z.array(boundedNumber(-100000, 100000)).length(3);
const color = z.array(boundedNumber(0, 1)).length(3);
const common = {
  expected_revision: z.string().regex(/^[0-9a-f]{64}$/).optional(),
  expected_session_id: z.string().uuid().optional(),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional(),
  validate_only: z.boolean().optional()
};
const options: Record<string, string> = {
  "set_linking": "light receivers blockers receiver_mode blocker_mode",
  "clear_linking": "light",
  "set_ray_visibility": "targets camera diffuse glossy transmission volume_scatter shadow holdout shadow_catcher",
  "restore_ray_visibility": "restore_token",
  "rig_create": "name rig targets intensity temperature_k exposure_ev visible_to_camera",
  "rig_remove": "name",
  "shaper_create": "name kind size location rotation_euler light visible_to_camera intensity",
  "shaper_remove": "name",
  "set_sky": "sun_elevation_deg sun_rotation_deg sun_size_deg sun_intensity air aerosols ozone altitude_m strength add_sun_light",
  "set_environment": "image rotation_deg strength visible_to_camera",
  "set_haze": "density anisotropy color absorption force replace_foreign",
  "local_fog_create": "name shape location size density anisotropy color falloff falloff_scale noise_scale noise_detail absorption",
  "local_fog_remove": "name",
  "emissive_volume": "target name color strength temperature_k density",
  "restore_light_shafts": "restore_token",
  "light_shafts": "light fog name volume_factor density anisotropy size color",
  "set_bloom": "name type threshold smoothness strength size quality clamp_max enable_for_render enable_for_preview",
  "remove": "name",
  "rig_update": "name rig targets intensity temperature_k exposure_ev visible_to_camera",
  "local_fog_update": "name shape location size density anisotropy color falloff falloff_scale noise_scale noise_detail absorption"
};

const required: Record<string, string[]> = {
  set_linking: ["light"], clear_linking: ["light"], set_ray_visibility: ["targets"],
  restore_ray_visibility: ["restore_token"], rig_create: ["name", "rig", "targets"],
  rig_update: ["name"], rig_remove: ["name"], shaper_create: ["name", "kind"],
  shaper_remove: ["name"], set_environment: ["image"], local_fog_create: ["name"],
  local_fog_remove: ["name"], local_fog_update: ["name"], light_shafts: ["light"], restore_light_shafts: ["restore_token"], emissive_volume: ["target"]
};

function valid(v: Record<string, unknown> & { action: string }) {
  if (v.action === "get") return Object.keys(v).every(k => ["action", "name", "names", "cursor", "limit"].includes(k));
  const allowed = new Set(["action", ...Object.keys(common), ...(options[v.action] ?? "").split(" ")]);
  if (Object.keys(v).some(k => !allowed.has(k))) return false;
  if (!v.expected_revision || !v.expected_session_id || !v.operation_id) return false;
  if (required[v.action]?.some(k => v[k] === undefined)) return false;
  if (v.action.startsWith("rig_") && Array.isArray(v.targets) && v.targets.length > 16) return false;
  if (v.action === "set_linking" && !v.receivers && !v.blockers) return false;
  if (v.action === "set_haze" && Number(v.density) > 0.5) return false;
  if (["set_environment", "set_sky"].includes(v.action) && Number(v.strength) > 20) return false;
  if (Array.isArray(v.size) && v.size.some(n => n <= 0)) return false;
  return true;
}

export const manage_lighting = z.strictObject({
  ...common,
  action: z.enum(["get","set_linking","clear_linking","set_ray_visibility","restore_ray_visibility","rig_create","rig_update","rig_remove","shaper_create","shaper_remove"]),
  name: name.optional(),
  names: names.optional(),
  cursor: z.number().int().min(0).max(1000000).optional(),
  limit: z.number().int().min(1).max(32).optional(),
  light: name.optional(),
  receivers: names.optional(),
  blockers: names.optional(),
  receiver_mode: z.enum(["include","exclude"]).optional(),
  blocker_mode: z.enum(["include","exclude"]).optional(),
  targets: names.optional(),
  camera: z.boolean().optional(),
  diffuse: z.boolean().optional(),
  glossy: z.boolean().optional(),
  transmission: z.boolean().optional(),
  volume_scatter: z.boolean().optional(),
  shadow: z.boolean().optional(),
  holdout: z.boolean().optional(),
  shadow_catcher: z.boolean().optional(),
  restore_token: name.optional(),
  rig: z.enum(["three_point","product_softbox","backlight_rim","chrome_softboxes","record_chamber_fill"]).optional(),
  intensity: boundedNumber(0.05, 20).optional(),
  temperature_k: boundedNumber(1000, 40000).optional(),
  exposure_ev: boundedNumber(-10, 10).optional(),
  visible_to_camera: z.boolean().optional(),
  kind: z.enum(["flag","reflector","softbox_panel","gobo_flag"]).optional(),
  size: vec.optional(),
  location: vec.optional(),
  rotation_euler: vec.optional()
}).refine(valid);

export const manage_atmosphere = z.strictObject({
  ...common,
  action: z.enum(["get","set_sky","set_environment","set_haze","local_fog_create","local_fog_update","local_fog_remove","light_shafts","restore_light_shafts","emissive_volume","remove"]),
  name: name.optional(),
  replace_foreign: z.boolean().optional(),
  sun_elevation_deg: boundedNumber(-10, 90).optional(),
  sun_rotation_deg: boundedNumber(0, 360).optional(),
  sun_size_deg: boundedNumber(0.05, 10).optional(),
  sun_intensity: boundedNumber(0, 10).optional(),
  air: boundedNumber(0, 10).optional(),
  aerosols: boundedNumber(0, 10).optional(),
  ozone: boundedNumber(0, 10).optional(),
  altitude_m: boundedNumber(0, 60000).optional(),
  strength: boundedNumber(0, 50).optional(),
  add_sun_light: z.boolean().optional(),
  image: name.optional(),
  rotation_deg: boundedNumber(-360, 360).optional(),
  visible_to_camera: z.boolean().optional(),
  density: boundedNumber(0, 5).optional(),
  anisotropy: boundedNumber(-0.9, 0.9).optional(),
  color: color.optional(),
  absorption: boundedNumber(0, 5).optional(),
  force: z.boolean().optional(),
  shape: z.enum(["box","sphere","cylinder"]).optional(),
  location: vec.optional(),
  size: vec.optional(),
  falloff: z.enum(["none","linear_z","radial","noise"]).optional(),
  falloff_scale: boundedNumber(0.01, 100).optional(),
  noise_scale: boundedNumber(0.01, 100).optional(),
  noise_detail: boundedNumber(0, 15).optional(),
  light: name.optional(),
  fog: name.optional(),
  restore_token: name.optional(),
  volume_factor: boundedNumber(0, 10).optional(),
  target: name.optional(),
  temperature_k: boundedNumber(1000, 40000).optional()
}).refine(valid);

export const configure_compositor = z.strictObject({
  ...common,
  action: z.enum(["get","set_bloom","remove"]),
  name: name.optional(),
  type: z.enum(["bloom","fog_glow","streaks"]).optional(),
  threshold: boundedNumber(0, 1000).optional(),
  smoothness: boundedNumber(0, 1).optional(),
  strength: boundedNumber(0, 100).optional(),
  size: boundedNumber(0, 1).optional(),
  quality: z.enum(["high","medium","low"]).optional(),
  clamp_max: boundedNumber(0, 10000).optional(),
  enable_for_render: z.boolean().optional(),
  enable_for_preview: z.boolean().optional()
}).refine(valid);
