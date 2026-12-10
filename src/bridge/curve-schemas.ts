import {z} from 'zod';
import {objectNameSchema,vector3Schema} from './schemas.js';
const name=objectNameSchema.refine(v=>Buffer.byteLength(v,'utf8')<=63);
const base={name:objectNameSchema,new_name:name,expected_revision:z.string().regex(/^[0-9a-f]{64}$/)};
const point=z.object({co:vector3Schema,radius:z.number().finite().min(.0001).max(100).default(1),tilt:z.number().finite().min(-100).max(100).default(0),weight:z.number().finite().min(.0001).max(100).optional()}).strict();
const def={kind:z.enum(['bezier','poly','nurbs']),points:z.array(point).min(2).max(1024),cyclic:z.boolean().default(false),resolution:z.number().int().min(2).max(32).default(12)};
const valid=(a:z.infer<z.ZodObject<typeof def>>)=> (!a.cyclic||a.points.length>=3) && a.points.every((p,i)=>(a.kind==='nurbs'||p.weight===undefined)&&(!i||p.co.some((x,j)=>x!==a.points[i-1]!.co[j]))) && (!a.cyclic||a.points[0]!.co.some((x,j)=>x!==a.points[a.points.length-1]!.co[j]));
export const createCurve=z.object({name,location:vector3Schema.default([0,0,0]),...def}).strict().refine(valid);
export const getCurve=z.object({name:objectNameSchema}).strict();
export const editCurve=z.object({...base,...def}).strict().refine(a=>a.name!==a.new_name&&valid(a));
export const sweepProfile=z.object({...base,radius:z.number().finite().min(.0001).max(100),bevel_resolution:z.number().int().min(0).max(4).default(2),caps:z.boolean().default(true)}).strict().refine(a=>a.name!==a.new_name);
export const convertToMesh=z.object(base).strict().refine(a=>a.name!==a.new_name);
export const loftProfiles = z.strictObject({
  name, profiles: z.array(z.array(vector3Schema).min(2).max(1024)).min(2).max(2048),
  closed: z.boolean().default(false), location: vector3Schema.default([0, 0, 0]),
  shading: z.enum(["flat", "smooth"]).default("smooth"),
  caps: z.boolean().optional(), resample: z.number().int().min(2).max(1024).optional(),
  alignment: z.enum(["as_given", "nearest"]).optional(), interpolation: z.enum(["linear", "smooth"]).optional()
}).refine(value =>
  (!value.closed || (value.profiles.every(row => row.length >= 3) && value.resample !== 2))
  && (!value.caps || value.closed)
  && (value.resample !== undefined || value.profiles.every(row => row.length === value.profiles[0]!.length))
);
