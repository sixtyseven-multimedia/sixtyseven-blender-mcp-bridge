import { z } from "zod";
import { commonOutputSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";

const name = z.string().min(1).max(63);
const rev = z.string().regex(/^[a-f0-9]{64}$/);
const frame = z.int().min(1).max(3000);
const vector = z.array(z.number()).length(3);
const channel = z.enum(["location.x","location.y","location.z","rotation.x","rotation.y","rotation.z","scale.x","scale.y","scale.z","visible",
  "light.energy","light.color.r","light.color.g","light.color.b","camera.lens","camera.focus_distance",
  "emission.strength","emission.color.r","emission.color.g","emission.color.b"]);
const ref = z.strictObject({ name, expected_object_revision: rev });
const key = z.strictObject({frame, value:z.number(), ease:z.enum(["constant","linear","ease_in","ease_out","ease_in_out"]).optional()});
const track = {target:name, channel, material_scope:z.enum(["shared","own"]).optional(), material_slot:z.int().min(0).max(63).optional()};
const op = z.discriminatedUnion("type", [
  z.strictObject({type:z.literal("return_to_rest")}),
  z.strictObject({type:z.literal("remove_look_at"),camera:name}),
  z.strictObject({type:z.literal("remove_handover"),carrier:name}),
  z.strictObject({type:z.literal("set_timeline"), fps:z.literal([24,25,30,50,60]),frame_start:frame,frame_end:frame}),
  z.strictObject({type:z.literal("create_carrier"),name,location:vector,rotation_euler:vector.optional(),parent:name.optional()}),
  z.strictObject({type:z.literal("attach"),object:ref,carrier:name}),
  z.strictObject({type:z.literal("detach"),object:ref}),
  z.strictObject({type:z.literal("delete_carrier"),name}),
  z.strictObject({type:z.literal("set_channel"),...track, keys:z.array(key).min(1).max(64),repeat:z.enum(["hold","continue"]).optional()}),
  z.strictObject({type:z.literal("remove_channel"),...track}),
  z.strictObject({type:z.literal("couple"),target:name,channel,source:name,source_channel:channel,factor:z.number(),offset:z.number()}),
  z.strictObject({type:z.literal("uncouple"),target:name,channel}),
  z.strictObject({type:z.literal("handover"),carrier:name,to:name,frame,local_pose:z.strictObject({location:vector,rotation_euler:vector}).optional()}),
  z.strictObject({type:z.literal("look_at"),camera:name,target:name,up:z.enum(["X","Y"]).optional()})
]);
const get = z.strictObject({targets:z.array(name).min(1).max(64).optional(), offset:z.int().min(0).optional(),limit:z.int().min(1).max(64).optional()});
const edit = z.strictObject({operation_id:z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),expected_session_id:z.uuid(),
  expected_animation_revision:rev, validate_only:z.boolean().optional(), ops:z.array(op).min(1).max(32)});
const evaluate = z.strictObject({expected_animation_revision:rev,frames:z.array(frame).min(1).max(64),
  objects:z.array(name).min(1).max(32), continuity:z.boolean().optional(),
  pairs:z.array(z.strictObject({a:name,b:name,min_gap_m:z.number().min(0).optional()})).max(32).optional()});

function tool(operation:"get_animation"|"edit_animation"|"evaluate_animation", inputSchema:z.ZodType,
              title:string, description:string):ToolDefinition {
  const readOnly = operation !== "edit_animation";
  return { name:`blender_${operation}`, operation, inputSchema, title, description, outputSchema:commonOutputSchema,
    annotations:readOnly ? readOnlyAnnotations : writeAnnotations, readOnly, text:()=>title+" completed." };
}

export const animationTools = [
  tool("get_animation",get,"Read animation","Read timeline, revision, carriers, dependencies and keyed channels in pages."),
  tool("edit_animation",edit,"Edit animation","Use return_to_rest alone before editing animated scenes. remove_handover removes the last switch. Use validate_only first. Local metres, Euler radians, integer frames. Keys ease forward. Use Empty carriers for mesh, text and curve objects. Scale 0.001 to 1000, hold only, no scaled handovers. Read object_revision with get_object and modifiers=summary."),
  tool("evaluate_animation",evaluate,"Evaluate animation","Sample evaluated local and world transforms and mesh gaps at frames, then restore the original time.")
];
