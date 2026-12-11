import { z } from "zod";
import { commonOutputSchema, nameSchema, vector3Schema } from "../bridge/schemas.js";
import { destructiveAnnotations, textFromObject, type ToolDefinition } from "./common.js";

const objectRef = z.strictObject({
  name: nameSchema,
  expected_object_revision: z.string().regex(/^[0-9a-f]{64}$/)
});
const name = nameSchema.refine(value => Buffer.byteLength(value, "utf8") <= 63);
export const organizeSchema = z.strictObject({
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  expected_session_id: z.uuid(),
  action: z.discriminatedUnion("type", [
    z.strictObject({ type: z.literal("join"), sources: z.array(objectRef).min(2).max(16),
      new_name: name.optional(), retire_source: z.boolean().default(false) }),
    z.strictObject({ type: z.literal("set_parent"), object: objectRef, parent: objectRef }),
    z.strictObject({ type: z.literal("clear_parent"), object: objectRef }),
    z.strictObject({ type: z.literal("create_collection"), name, parent_collection: nameSchema.optional() }),
    z.strictObject({ type: z.literal("move_collection"), object: objectRef, collection: nameSchema }),
    z.strictObject({ type: z.literal("link_collection"), object: objectRef, collection: nameSchema }),
    z.strictObject({ type: z.literal("instance"), name, collection: nameSchema,
      location: vector3Schema.default([0, 0, 0]) }),
    z.strictObject({ type: z.literal("delete_empty_collection"), collection: nameSchema })
  ])
});

export const organizeTool: ToolDefinition = {
  name: "blender_organize_objects",
  operation: "organize_objects",
  title: "Organize Blender objects",
  description: "Join local meshes into a new object, adjust parenting while preserving world transforms, manage scene collections, or create a collection instance. Requires current revisions for object inputs. Deletion is limited to empty, unreferenced collections.",
  inputSchema: organizeSchema,
  outputSchema: commonOutputSchema,
  annotations: destructiveAnnotations,
  readOnly: false,
  text: result => textFromObject("Organized objects", result)
};
