import {z} from 'zod';
import {objectNameSchema as name,vector3Schema as vec} from './schemas.js';
const newName=name.refine(v=>Buffer.byteLength(v,'utf8')<=63);
const rev=z.string().regex(/^[0-9a-f]{64}$/);
const pair=z.array(z.number().finite().min(-1000).max(1000)).length(2);
export const customSweep=z.object({name:newName,path:z.array(vec).min(2).max(2048),profile:z.array(pair).min(2).max(1000),up:vec.default([0,0,1]),closed_profile:z.boolean().default(true),caps:z.boolean().default(false),location:vec.default([0,0,0])}).strict().refine(a=>(!a.closed_profile||a.profile.length>=3)&&(!a.caps||a.closed_profile)&&new Set(a.profile.map(p=>JSON.stringify(p))).size===a.profile.length&&a.path.every((p,i)=>!i||p.some((v,j)=>v!==a.path[i-1]![j])));
export const evaluatedMesh=z.object({name,domain:z.enum(['vertices','edges','faces']).default('vertices'),offset:z.number().int().min(0).max(6_291_456).default(0),limit:z.number().int().min(1).max(4096).default(128)}).strict();
const tolerance = z.number().positive().max(1e6).optional();
const relativeTolerance = z.number().positive().max(1).optional();
const thresholds = {tolerance,tolerance_rel:relativeTolerance};
const mirrorPlane = z.strictObject({point:vec,normal:vec});
const toleranceCheck = (type: "duplicate_vertices" | "planarity" | "self_intersections") =>
  z.strictObject({type:z.literal(type),...thresholds});
const check = z.discriminatedUnion("type",[
  toleranceCheck("duplicate_vertices"),
  toleranceCheck("planarity"),
  z.strictObject({type:z.literal("poles")}),
  z.strictObject({type:z.literal("normal_orientation")}),
  toleranceCheck("self_intersections"),
  z.strictObject({type:z.literal("mirror_symmetry"),...thresholds,
    axis:z.enum(["x","y","z"]).optional(),plane:mirrorPlane.optional()}),
  z.strictObject({type:z.literal("thickness"),min_thickness:z.number().positive().max(1e6),
    samples:z.number().int().min(1).max(1024).optional()})
]).superRefine((entry,context) => {
  if ("tolerance" in entry && entry.tolerance !== undefined && entry.tolerance_rel !== undefined)
    context.addIssue({code:"custom",message:"Specify only one tolerance.",path:["tolerance_rel"]});
  if (entry.type === "mirror_symmetry" && entry.plane) {
    if (entry.axis !== undefined)
      context.addIssue({code:"custom",message:"Specify either axis or plane.",path:["plane"]});
    if (entry.plane.normal.every(value => value === 0))
      context.addIssue({code:"custom",message:"Plane normal must be nonzero.",path:["plane","normal"]});
  }
});
export const analyzeGeometry=z.object({name,evaluated:z.boolean().default(false),checks:z.array(check).max(7).optional()}).strict();
export const booleanMesh=z.object({name,operand_name:name,new_name:newName,expected_revision:rev,operand_revision:rev,operation:z.enum(['union','difference','intersect']),solver:z.enum(['EXACT','FLOAT','MANIFOLD']).optional()}).strict().refine(a=>new Set([a.name,a.operand_name,a.new_name]).size===3);
