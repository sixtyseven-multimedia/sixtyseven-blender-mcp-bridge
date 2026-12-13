import { NATIVE_PREVIEW } from "../tools/preview-limits.js";
import { H8_FIELDS } from "./h8-fields.js";
import { z } from "zod";

export const MAX_NAME_LENGTH = 128;

const finite = z.number().finite();
const boundedNumber = (min: number, max: number) => finite.min(min).max(max);

export const nameSchema = z
  .string()
  .min(1)
  .max(MAX_NAME_LENGTH)
  .refine((value) => !value.includes("\0"), "Names must not contain null bytes.");

export const objectNameSchema = nameSchema.describe("Exact Blender object name.");
export const materialNameSchema = nameSchema.describe("Exact Blender material name.");
export const collectionNameSchema = nameSchema.describe("Exact Blender collection name.");

export const relativeBlendPathSchema = z
  .string()
  .min(1)
  .max(256)
  .refine((value) => !value.includes("\0"), "Path must not contain null bytes.")
  .refine((value) => !/^(?:[\\/]|[A-Za-z]:)/.test(value), "Path must be relative.")
  .refine((value) => value.split(/[\\/]/).every((part) => part !== ".."), "Path traversal is not allowed.")
  .refine((value) => value.toLowerCase().endsWith(".blend"), "Path must end in .blend.");

export const vector3Schema = z.array(boundedNumber(-1_000_000, 1_000_000)).length(3);
export const scaleVector3Schema = z.array(boundedNumber(-1_000_000, 1_000_000)).length(3);
export const colorRgbSchema = z.array(boundedNumber(0, 1)).length(3);
export const colorRgbaSchema = z.array(boundedNumber(0, 1)).length(4);

export const objectTypes = [
  "mesh",
  "curve",
  "surface",
  "meta",
  "font",
  "armature",
  "lattice",
  "empty",
  "light",
  "camera",
  "speaker",
  "volume",
  "grease_pencil"
] as const;

export const primitiveTypes = ["cube", "plane", "uv_sphere", "ico_sphere", "cylinder", "cone", "torus"] as const;
export const lightTypes = ["point", "sun", "spot", "area"] as const;
export const blendMethods = ["opaque", "blend", "hashed", "clip"] as const;

export const noInputSchema = z.object({}).strict();

export const getSceneSummarySchema = z
  .object({
    include_hidden: z.boolean().default(false),
    object_types: z.array(z.enum(objectTypes)).max(objectTypes.length).optional(),
    max_objects: z.number().int().min(1).max(5000).default(100)
  })
  .strict();

export const getObjectSchema = z
  .object({
    name: objectNameSchema,
    modifiers: z.enum(["summary", "full"]).optional()
  })
  .strict();

export const createPrimitiveSchema = z
  .object({
    primitive_type: z.enum(primitiveTypes),
    name: nameSchema,
    location: vector3Schema.default([0, 0, 0]),
    rotation_euler: vector3Schema.default([0, 0, 0]),
    scale: scaleVector3Schema.default([1, 1, 1]),
    collection_name: collectionNameSchema.optional(),
    name_conflict: z.enum(["error", "unique"]).default("error"),
    vertices: z.number().int().min(3).max(256).optional(),
    segments: z.number().int().min(3).max(256).optional(),
    ring_count: z.number().int().min(3).max(128).optional(),
    radius: boundedNumber(0.001, 10000).optional(),
    major_radius: boundedNumber(0.001, 10000).optional(),
    minor_radius: boundedNumber(0.001, 10000).optional(),
    depth: boundedNumber(0.001, 10000).optional()
  })
  .strict()
  .superRefine((value, context) => {
    const allowed: Record<(typeof primitiveTypes)[number], string[]> = {
      cube: [],
      plane: ["radius"],
      uv_sphere: ["segments", "ring_count", "radius"],
      ico_sphere: ["segments", "radius"],
      cylinder: ["vertices", "radius", "depth"],
      cone: ["vertices", "radius", "depth"],
      torus: ["major_radius", "minor_radius", "segments"]
    };
    const baseKeys = new Set([
      "primitive_type",
      "name",
      "location",
      "rotation_euler",
      "scale",
      "collection_name",
      "name_conflict",
      ...allowed[value.primitive_type]
    ]);
    for (const key of Object.keys(value)) {
      if (!baseKeys.has(key)) {
        context.addIssue({
          code: z.ZodIssueCode.custom,
          message: `${key} is not supported for ${value.primitive_type}`,
          path: [key]
        });
      }
    }
  });

export const duplicateObjectSchema = z
  .object({
    source_name: objectNameSchema,
    new_name: nameSchema,
    linked_data: z.boolean().default(false),
    location: vector3Schema.optional(),
    rotation_euler: vector3Schema.optional(),
    scale: scaleVector3Schema.optional()
  })
  .strict();

export const renameObjectSchema = z
  .object({
    current_name: objectNameSchema,
    new_name: nameSchema
  })
  .strict();

export const setTransformSchema = z
  .object({
    name: objectNameSchema,
    location: vector3Schema.optional(),
    rotation_euler: vector3Schema.optional(),
    scale: scaleVector3Schema.optional(),
    allow_zero_scale: z.boolean().default(false)
  })
  .strict()
  .superRefine((value, context) => {
    if (!value.location && !value.rotation_euler && !value.scale) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "At least one transform field is required." });
    }
    if (value.scale && !value.allow_zero_scale && value.scale.some((component) => component === 0)) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "Zero scale requires allow_zero_scale=true.", path: ["scale"] });
    }
  });

export const setVisibilitySchema = z
  .object({
    name: objectNameSchema,
    hide_viewport: z.boolean().optional(),
    hide_render: z.boolean().optional()
  })
  .strict()
  .superRefine((value, context) => {
    if (value.hide_viewport === undefined && value.hide_render === undefined) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "At least one visibility field is required." });
    }
  });

export const materialSchema = z
  .object({
    material_name: materialNameSchema,
    create_if_missing: z.boolean().default(true),
    base_color: colorRgbaSchema.optional(),
    metallic: boundedNumber(0, 1).optional(),
    roughness: boundedNumber(0, 1).optional(),
    specular_ior_level: boundedNumber(0, 1).optional(),
    transmission_weight: boundedNumber(0, 1).optional(),
    alpha: boundedNumber(0, 1).optional(),
    emission_color: colorRgbSchema.optional(),
    emission_strength: boundedNumber(0, 1000).optional(),
    ior: boundedNumber(1, 10).optional(),
    diffuse_roughness: boundedNumber(0, 1).optional(),
    specular_tint: colorRgbSchema.optional(),
    anisotropic: boundedNumber(0, 1).optional(),
    anisotropic_rotation: boundedNumber(0, 1).optional(),
    coat_weight: boundedNumber(0, 1).optional(),
    coat_roughness: boundedNumber(0, 1).optional(),
    coat_ior: boundedNumber(1, 10).optional(),
    coat_tint: colorRgbSchema.optional(),
    sheen_weight: boundedNumber(0, 1).optional(),
    sheen_roughness: boundedNumber(0, 1).optional(),
    sheen_tint: colorRgbSchema.optional(),
    subsurface_weight: boundedNumber(0, 1).optional(),
    subsurface_radius: z.array(boundedNumber(0, 10000)).length(3).optional(),
    subsurface_scale: boundedNumber(0, 10000).optional(),
    subsurface_ior: boundedNumber(1, 10).optional(),
    subsurface_anisotropy: boundedNumber(0, 1).optional(),
    thin_film_thickness: boundedNumber(0, 10000).optional(),
    thin_film_ior: boundedNumber(1, 10).optional(),
    thin_wall: z.boolean().optional(),
    transmission_dispersion_scale: boundedNumber(0, 1).optional(),
    distribution: z.enum(["GGX", "MULTI_GGX"]).optional(),
    subsurface_method: z.enum(["BURLEY", "RANDOM_WALK", "RANDOM_WALK_SKIN", "RANDOM_WALK_LEGACY"]).optional(),
    displacement_method: z.enum(["BUMP", "DISPLACEMENT", "BOTH"]).optional(),
    use_backface_culling: z.boolean().optional(),
    thickness_mode: z.enum(["SPHERE", "SLAB"]).optional(),
    pass_index: z.number().int().min(0).max(32767).optional(),
    blend_method: z.enum(blendMethods).optional()
  })
  .strict();

export const assignMaterialSchema = z
  .object({
    object_name: objectNameSchema,
    material_name: materialNameSchema,
    slot_index: z.number().int().min(0).max(31).optional(),
    replace_existing: z.boolean().default(false)
  })
  .strict();

const lightExtras = {
  temperature_k: boundedNumber(1000, 40000).optional(),
  sun_angle_deg: boundedNumber(0, 180).optional(),
  area_shape: z.enum(["SQUARE","RECTANGLE","DISK","ELLIPSE"]).optional(),
  size_y: boundedNumber(0.001, 10000).optional(),
  spread_deg: boundedNumber(0, 180).optional(),
  soft_falloff: z.boolean().optional(),
  show_cone: z.boolean().optional(),
  cast_shadow: z.boolean().optional(),
  cutoff_distance: boundedNumber(0, 1000000).optional(),
  normalize: z.boolean().optional(),
  exposure_ev: boundedNumber(-10, 10).optional(),
  diffuse_factor: boundedNumber(0, 10).optional(),
  specular_factor: boundedNumber(0, 10).optional(),
  transmission_factor: boundedNumber(0, 10).optional(),
  volume_factor: boundedNumber(0, 10).optional(),
  cycles_max_bounces: z.number().int().min(0).max(1024).optional(),
  cycles_mis: z.boolean().optional(),
  cycles_portal: z.boolean().optional(),
  cycles_caustics: z.boolean().optional()
};

export const createLightSchema = z
  .object({
    name: nameSchema,
    light_type: z.enum(lightTypes),
    location: vector3Schema.default([0, 0, 0]),
    rotation_euler: vector3Schema.default([0, 0, 0]),
    energy: boundedNumber(0, 1_000_000).default(10),
    color: colorRgbSchema.default([1, 1, 1]),
    size: boundedNumber(0.001, 10000).optional(),
    radius: boundedNumber(0.001, 10000).optional(),
    spot_size: boundedNumber(0.001, Math.PI).optional(),
    ...lightExtras,
    spot_blend: boundedNumber(0, 1).optional()
  })
  .strict();

export const updateLightSchema = z
  .object({
    name: objectNameSchema,
    location: vector3Schema.optional(),
    rotation_euler: vector3Schema.optional(),
    energy: boundedNumber(0, 1_000_000).optional(),
    color: colorRgbSchema.optional(),
    size: boundedNumber(0.001, 10000).optional(),
    radius: boundedNumber(0.001, 10000).optional(),
    spot_size: boundedNumber(0.001, Math.PI).optional(),
    ...lightExtras,
    spot_blend: boundedNumber(0, 1).optional()
  })
  .strict();

export const cameraSchema = z
  .object({
    dof_enabled: z.boolean().optional(),
    dof_focus_object: z.string().max(63).optional(),
    dof_focus_distance_m: boundedNumber(0.001, 1000000).optional(),
    dof_fstop: boundedNumber(0.1, 128).optional(),
    dof_blades: z.number().int().min(0).max(16).refine(n => n === 0 || n >= 3).optional(),
    dof_rotation_deg: boundedNumber(-180, 180).optional(),
    dof_ratio: boundedNumber(0.1, 10).optional(),
    camera_name: nameSchema,
    create_if_missing: z.boolean().default(true),
    set_active: z.boolean().default(true),
    location: vector3Schema.optional(),
    rotation_euler: vector3Schema.optional(),
    lens_mm: boundedNumber(1, 500).optional(),
    sensor_width_mm: boundedNumber(1, 100).optional(),
    clip_start: boundedNumber(0.001, 10000).optional(),
    clip_end: boundedNumber(0.01, 1_000_000).optional(),
    camera_type: z.enum(["perspective", "orthographic"]).optional(),
    ortho_scale: boundedNumber(0.001, 100000).optional()
  })
  .strict()
  .superRefine((value, context) => {
    if (value.clip_start !== undefined && value.clip_end !== undefined && value.clip_start >= value.clip_end) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "clip_start must be lower than clip_end." });
    }
  });

export const setWorldSchema = z
  .object({
    color: colorRgbSchema.optional(),
    strength: boundedNumber(0, 1000).optional()
  })
  .strict()
  .superRefine((value, context) => {
    if (!value.color && value.strength === undefined) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "At least one world field is required." });
    }
  });

export const addModifierSchema = z
  .discriminatedUnion("modifier_type", [
    z
      .object({
        object_name: objectNameSchema,
        modifier_type: z.literal("bevel"),
        modifier_name: nameSchema.optional(),
        width: boundedNumber(0, 10000).default(0.1),
        segments: z.number().int().min(1).max(64).default(1),
        limit_method: z.enum(["none", "angle", "weight"]).default("none"),
        offset_type: z.enum(["offset","width","depth","percent","absolute"]).optional(),
        width_pct: boundedNumber(0, 100).optional(),
        affect: z.enum(["vertices","edges"]).optional(),
        angle_limit_deg: boundedNumber(0, 180).optional(),
        profile_shape: boundedNumber(0, 1).optional(),
        profile_points: z.array(z.array(boundedNumber(0.000001, 0.999999)).length(2)).min(1).max(16).optional(),
        clamp_overlap: z.boolean().optional(),
        loop_slide: z.boolean().optional(),
        miter_outer: z.enum(["sharp","patch","arc"]).optional(),
        miter_inner: z.enum(["sharp","arc"]).optional(),
        spread: boundedNumber(0, 10000).optional(),
        intersection_method: z.enum(["adjacent","cutoff"]).optional(),
        harden_normals: z.boolean().optional(),
        face_strength: z.enum(["none","new","affected","all"]).optional(),
        material_slot: z.number().int().min(-1).max(32767).optional(),
        mark_sharp: z.boolean().optional()
      })
      .strict()
      .refine(value => (value.width_pct !== undefined) === (value.offset_type === "percent"), {
        path: ["width_pct"], message: "Percent offset and width_pct must be supplied together."
      })
      .refine(value => !(value.profile_points && value.profile_shape !== undefined), {
        path: ["profile_points"], message: "Choose either a custom profile or a profile shape."
      })
      .refine(value => value.profile_points?.every(([x, y], i, points) =>
        i === 0 || (points[i - 1]![0]! > x! && points[i - 1]![1]! < y!)) ?? true, {
        path: ["profile_points"], message: "Order interior points with decreasing X and increasing Y."
      }),
    z
      .object({
        object_name: objectNameSchema,
        modifier_type: z.literal("subdivision_surface"),
        modifier_name: nameSchema.optional(),
        levels_viewport: z.number().int().min(0).max(6).default(1),
        levels_render: z.number().int().min(0).max(6).default(1),
        subdivision_type: z.enum(["catmull_clark", "simple"]).default("catmull_clark"),
        use_creases: z.boolean().optional(),
        boundary_smooth: z.enum(["preserve_corners","all"]).optional()
      })
      .strict(),
    z
      .object({
        object_name: objectNameSchema,
        modifier_type: z.literal("solidify"),
        modifier_name: nameSchema.optional(),
        thickness: boundedNumber(-10000, 10000).default(0.1),
        offset: boundedNumber(-1, 1).default(0),
        even_offset: z.boolean().optional(),
        fill_rim: z.boolean().optional(),
        thickness_clamp: boundedNumber(0, 100).optional(),
        material_offset: z.number().int().min(-32768).max(32767).optional(),
        rim_material_offset: z.number().int().min(-32768).max(32767).optional()
      })
      .strict(),
    z.strictObject({
      object_name: objectNameSchema, modifier_type: z.literal("array"), modifier_name: nameSchema.optional(),
      count: z.number().int().min(1).max(128).default(2), relative_offset: vector3Schema.default([1, 0, 0]),
      constant_offset: vector3Schema.optional(), merge: z.boolean().default(false),
      merge_threshold: boundedNumber(0, 100).default(0.001)
    }),
    z.strictObject({
      object_name: objectNameSchema, modifier_type: z.literal("weld"), modifier_name: nameSchema.optional(),
      weld_mode: z.enum(["all", "connected"]).default("all"), merge_threshold: boundedNumber(0, 100).default(0.001)
    }),
    z.strictObject({
      object_name: objectNameSchema, modifier_type: z.literal("triangulate"), modifier_name: nameSchema.optional(),
      quad_method: z.enum(["beauty", "fixed", "fixed_alternate", "shortest_diagonal", "longest_diagonal"]).default("shortest_diagonal"),
      ngon_method: z.enum(["beauty", "clip"]).default("beauty"),
      min_vertices: z.number().int().min(4).max(128).default(4), keep_custom_normals: z.boolean().default(false)
    }),
    z.strictObject({
      object_name: objectNameSchema, modifier_type: z.literal("boolean"), modifier_name: nameSchema.optional(),
      operand_name: objectNameSchema, operation: z.enum(["union", "difference", "intersect"]).default("difference"),
      solver: z.enum(["EXACT", "FLOAT", "MANIFOLD"]).default("EXACT")
    }),
    z
      .object({
        object_name: objectNameSchema,
        modifier_type: z.literal("weighted_normal"),
        modifier_name: nameSchema.optional(),
        mode: z.enum(["face_area", "corner_angle", "face_area_with_angle"]).default("face_area"),
        weight: z.number().int().min(1).max(100).default(50),
        threshold: boundedNumber(0, 10).default(0.01),
        keep_sharp: z.boolean().default(true),
        face_influence: z.boolean().default(false)
      })
      .strict(),
    z
      .object({
        object_name: objectNameSchema,
        modifier_type: z.literal("mirror"),
        modifier_name: nameSchema.optional(),
        use_axis: z.array(z.boolean()).length(3).default([true, false, false]),
        merge: z.boolean().default(true),
        merge_threshold: boundedNumber(0, 100).default(0.001),
        mirror_object_name: objectNameSchema.optional(),
        bisect_axis: z.array(z.boolean()).length(3).optional(),
        flip_axis: z.array(z.boolean()).length(3).optional(),
        clipping: z.boolean().optional()
      })
      .strict()
  ]);

export const removeModifierSchema = z
  .object({
    object_name: objectNameSchema,
    modifier_name: nameSchema
  })
  .strict();

export const deleteObjectsSchema = z
  .object({
    names: z
      .array(z.string().min(1)
      .refine((name) => [...name].length <= MAX_NAME_LENGTH, "Name must contain at most 128 Unicode code points.")
      .refine((name) => !name.includes("\0"), "Names must not contain null bytes.")
      .meta({ description: "Exact Blender object name.", maxLength: MAX_NAME_LENGTH }))
      .min(1)
      .max(50)
      .superRefine((names, context) => {
        const seen = new Set<string>();
        for (const [index, name] of names.entries()) {
          if (seen.has(name)) {
            context.addIssue({ code: z.ZodIssueCode.custom, message: "Duplicate object names are not allowed.", path: [index] });
          }
          seen.add(name);
        }
      })
  })
  .strict();

export const renderPreviewSchema = z
  .object({
    width: z.number().int().min(64).max(NATIVE_PREVIEW.maxEdge).default(512),
    height: z.number().int().min(64).max(NATIVE_PREVIEW.maxEdge).default(512),
    samples: z.number().int().min(1).max(64).default(16),
    format: z.enum(NATIVE_PREVIEW.formats).default("jpeg"),
    quality: z.number().int().min(30).max(95).default(85),
    camera_name: objectNameSchema.optional(),
    transparent_background: z.boolean().default(false),
    stats: z.boolean().optional(),
    rois: z.array(z.strictObject({
      x0: boundedNumber(0, 1), y0: boundedNumber(0, 1),
      x1: boundedNumber(0, 1), y1: boundedNumber(0, 1),
      sharpness: z.boolean().optional()
    }).refine(r => r.x0 < r.x1 && r.y0 < r.y1)).max(8).optional(),
    evaluate_modifiers: z.boolean().optional(),
    view_mode: z.enum(H8_FIELDS.PREVIEW_MODES).optional(),
    view: z.enum([...H8_FIELDS.PREVIEW_VIEWS, "custom"]).optional(),
    azimuth_deg: boundedNumber(-180, 180).optional(),
    elevation_deg: boundedNumber(-89, 89).optional(),
    matcap: z.enum(["clay", "stripes_h", "stripes_v", "normals"]).optional(),
    cavity: z.boolean().optional(),
    frame_names: z.array(objectNameSchema).min(1).max(32).optional(),
    section: z.strictObject({
      axis: z.enum(["x", "y", "z"]), offset: boundedNumber(-1e6, 1e6), keep: z.enum(["positive", "negative"])
    }).optional(),
    frames: z.array(z.int().min(1).max(3000)).min(1).max(8).optional(),
    views: z.array(z.enum(["front","back","left","right","top","iso","custom"])).min(2).max(4).optional(),
    focus_names: z.array(objectNameSchema).min(1).max(H8_FIELDS.MAX_FOCUS_NAMES).optional(),
    material_names: z.array(materialNameSchema).min(1).max(6).optional(),
    geometry: z.enum(["sphere", "chamfered_box", "curved_panel", "plane", "cylinder", "torus"]).optional(),
    lighting: z.enum(["studio_neutral", "three_point", "backlit_glass", "dark_room_emissive", "overhead_soft"]).optional(),
    background: z.enum(["neutral_gray", "dark", "checker"]).optional(),
    exposure_ev: z.number().min(-6).max(6).optional(),
    engine: z.enum(["eevee", "cycles"]).optional(),
    uv_test: z.boolean().optional(),
    layout: z.enum(["single", "sheet"]).optional()
  })
  .strict()
  .superRefine((value, context) => {
    const sceneCamera = ["scene", "lighting"].includes(value.view_mode ?? "scene");
    const material = value.view_mode === "material";
    const custom = value.view === "custom" || value.views?.includes("custom");
    const invalidAngles = custom ? value.azimuth_deg === undefined || value.elevation_deg === undefined
      : value.azimuth_deg !== undefined || value.elevation_deg !== undefined;
    if (invalidAngles || value.views && value.view !== undefined ||
        value.frame_names && (value.focus_names || new Set(value.frame_names).size !== value.frame_names.length) ||
        value.matcap && value.view_mode !== "matcap" ||
        (material || sceneCamera) && [value.cavity, value.frame_names, value.section, value.views].some(v => v !== undefined)) {
      context.addIssue({ code: "custom", path: ["view"], message: "Use modeling options, one view or views, both angles for custom, and either frame or focus." });
    }
    const materialFields = [value.material_names, value.geometry, value.lighting, value.background,
      value.exposure_ev, value.engine, value.uv_test, value.layout];
    if (material) {
      if (!value.material_names || new Set(value.material_names).size !== value.material_names.length ||
        (value.layout === "single" && value.material_names.length !== 1) ||
        value.view !== undefined || value.focus_names !== undefined) {
        context.addIssue({ code: "custom", path: ["material_names"], message: "Supply distinct material names and use sheet layout for multiple materials." });
      }
    } else if (materialFields.some(field => field !== undefined)) {
      context.addIssue({ code: "custom", path: ["view_mode"], message: "Material fields require material view mode." });
    }
    if (sceneCamera && (value.focus_names !== undefined || (value.view !== undefined && value.view !== "camera")) ||
        !sceneCamera && (value.view === "camera" || value.camera_name !== undefined)) {
      context.addIssue({ code: z.ZodIssueCode.custom, path: ["view"], message: "Use a scene camera or a modeling view with optional focus objects." });
    }
    if (value.focus_names && new Set(value.focus_names).size !== value.focus_names.length) {
      context.addIssue({ code: z.ZodIssueCode.custom, path: ["focus_names"], message: "Focus names must be distinct." });
    }
    if (value.width * value.height > 4_194_304) {
      context.addIssue({ code: z.ZodIssueCode.custom, message: "Preview pixel count must not exceed 4,194,304." });
    }
  });

export const saveCopySchema = z
  .object({
    relative_path: relativeBlendPathSchema,
    compress: z.boolean().default(true),
    create_directories: z.boolean().default(false)
  })
  .strict();

export const commonOutputSchema = z.object({
  ok: z.boolean(),
  request_id: z.string().optional(),
  result: z.unknown().optional(),
  warnings: z.array(z.string()).optional(),
  error: z
    .object({
      code: z.string(),
      message: z.string(),
      details: z.record(z.string(), z.unknown()).optional()
    })
    .optional()
});
