import { z } from "zod";
import { objectNameSchema, vector3Schema } from "./schemas.js";

// Local Blender-side bounds; MCP transport size is limited separately by the request byte limit.
export const MAX_VERTICES = 2_097_152;
export const MAX_EDGES = 6_291_456;
export const MAX_FACES = 2_097_152;
export const MAX_CORNERS = 8_388_608;
export const MAX_PAGE = 4096;
// Mesh data sent through MCP is transport-bound long before the local bounds apply: smaller caps on request payload arrays.
export const MAX_CREATE_VERTICES = 262_144;
export const MAX_CREATE_EDGES = 524_288;
export const MAX_CREATE_FACES = 262_144;
export const MAX_CREATE_CORNERS = 1_048_576;
export const MAX_SELECTION = 262_144;
const name = objectNameSchema.refine(v => Buffer.byteLength(v, "utf8") <= 63, "New names must be at most 63 UTF-8 bytes.");
const index = z.number().int().min(0).max(MAX_EDGES - 1);
const indexList = (min: number, max: number) => z.array(index).min(min).max(max).refine(v => new Set(v).size === v.length, "Duplicate indices are not allowed.");
const mode = z.enum(["flat", "smooth"]);
const nonzero = vector3Schema.refine(v => v.some(c => c !== 0), "Vector must not be zero.");
const selection = z.discriminatedUnion("mode", [
  z.object({mode: z.literal("all")}).strict(),
  z.object({mode: z.literal("indices"), indices: indexList(1, MAX_SELECTION)}).strict()
]);
const base = {name: objectNameSchema, new_name: name, expected_revision: z.string().regex(/^[0-9a-f]{64}$/)};
export const getMeshSchema = z.object({name: objectNameSchema, domain: z.enum(["vertices", "edges", "faces"]).default("vertices"), offset: z.number().int().min(0).max(MAX_EDGES).default(0), limit: z.number().int().min(1).max(MAX_PAGE).default(128)}).strict();
export const createMeshSchema = z.object({name, vertices: z.array(vector3Schema).min(1).max(MAX_CREATE_VERTICES), edges: z.array(indexList(2,2)).max(MAX_CREATE_EDGES).default([]), faces: z.array(indexList(3,64)).max(MAX_CREATE_FACES).default([]), location: vector3Schema.default([0,0,0]), shading: mode.default("flat")}).strict().superRefine((v,ctx) => {
  const issue = (message: string) => ctx.addIssue({code: "custom", message});
  if ([...v.edges,...v.faces].some(e => e.some(i => i >= v.vertices.length))) issue("Vertex index out of range.");
  if (v.faces.reduce((n,f) => n+f.length,0)>MAX_CREATE_CORNERS) issue("Too many face corners.");
  for (const a of [v.edges,v.faces]) if (new Set(a.map(e => [...e].sort((x,y)=>x-y).join(","))).size !== a.length) issue("Duplicate edge or face.");
});
export const setShadingSchema = z.object({...base, mode}).strict().refine(v => v.name !== v.new_name, "New name must differ from source name.");
const positive = z.number().finite().min(0.000001).max(100);
export const editMeshSchema = z.discriminatedUnion("operation", [
  z.object({...base, operation:z.literal("translate"), selection, delta:nonzero}).strict(),
  z.object({...base, operation:z.literal("bevel"), selection, offset:positive, segments:z.number().int().min(1).max(4).default(1)}).strict(),
  z.object({...base, operation:z.literal("subdivide"), selection, cuts:z.number().int().min(1).max(4).default(1)}).strict(),
  z.object({...base, operation:z.literal("extrude"), selection, delta:nonzero}).strict(),
  z.object({...base, operation:z.literal("inset"), selection, thickness:positive}).strict(),
  z.object({...base, operation:z.literal("smooth"), selection, factor:z.number().finite().min(0.01).max(1).default(0.5), iterations:z.number().int().min(1).max(5).default(1)}).strict(),
  z.object({...base, operation:z.literal("recalculate_normals")}).strict(),
  z.object({...base, operation:z.literal("bisect"), plane_point:vector3Schema, plane_normal:nonzero}).strict()
]).refine(v => v.name !== v.new_name, "New name must differ from source name.");
