import { z } from "zod";
import { commonOutputSchema } from "../bridge/schemas.js";
import { readOnlyAnnotations, writeAnnotations, type ToolDefinition } from "./common.js";

const name = z.string().regex(/^[A-Za-z0-9_-]{1,48}$/);
const frame = z.int().min(0).max(1048574);
const size = z.int().min(64).max(4096).optional();
const object = z.string().min(1).max(255);
const start = z.strictObject({
  operation_id:z.string().regex(/^[A-Za-z0-9_-]{1,64}$/), expected_session_id:z.uuid(),
  name, format:z.enum(["png","jpeg","mp4","glb"]), frame_start:frame.optional(), frame_end:frame.optional(),
  width:size, height:size, fps:z.number().min(0.001).max(32767).optional(), camera_name:object.optional(),
  engine:z.enum(["CYCLES","EEVEE","BLENDER_EEVEE","WORKBENCH","BLENDER_WORKBENCH"]).optional(),
  samples:z.int().min(1).max(4096).optional(), transparent_background:z.boolean().optional(),
  quality:z.int().min(1).max(100).optional(), exclude_objects:z.array(object).max(32).optional(),
  bake_materials:z.boolean().optional(), animation:z.boolean().optional(), profile:z.enum(["full","web"]).optional(),
  texture_max_size:z.int().min(256).max(4096).optional(), compress:z.boolean().optional(),
  cameras:z.boolean().optional(), lights:z.boolean().optional(),
  resume:z.boolean().optional(), validate_only:z.boolean().optional()
});

function tool(operation:"start_export"|"get_export"|"cancel_export", inputSchema:z.ZodType,
              title:string, description:string):ToolDefinition {
  const readOnly = operation === "get_export";
  return { name:`blender_${operation}`, operation, inputSchema, title, description, outputSchema:commonOutputSchema,
    annotations:readOnly ? readOnlyAnnotations : writeAnnotations, readOnly, timeoutKind:"render", text:()=>title+" completed." };
}

export const exportTools = [
  tool("start_export",start,"Start export","Export a snapshot in the background; returns at once, poll get_export until done. Scene defaults. Equal start/end for a still. PNG supports alpha. MP4 (also a whole animation): H.264 without audio at exports/<name>/<name>.mp4, even dimensions, retains PNGs. GLB web (default) or full, bake_materials defaults on, optional single animation clip, no image settings. Resume with the same name, format and settings."),
  tool("get_export",z.strictObject({name:name.optional(),preview_frame:frame.optional()}),"Read export","List jobs or read one by name: state, progress, ETA, error; file and file_bytes once MP4/GLB is done. Optionally preview a completed frame."),
  tool("cancel_export",z.strictObject({name}),"Cancel export","Stop the active export and retain completed frames for resume.")
];
