import { z } from "zod";
import { addModifierSchema, commonOutputSchema, nameSchema } from "../bridge/schemas.js";
import { destructiveAnnotations, textFromObject, type ToolDefinition } from "./common.js";

const revision = z.string().regex(/^[0-9a-f]{64}$/);
const definition = z.union(addModifierSchema.options.map(option => {
  const shape = { ...option.shape } as Record<string, z.ZodType>;
  delete shape.object_name;
  delete shape.modifier_name;
  return z.strictObject(shape);
})).refine(value => addModifierSchema.safeParse({ ...value, object_name: "Replacement" }).success, {
  message: "Use fields permitted by the replacement modifier type."
});

export const manageSchema = z.strictObject({
  name: nameSchema,
  expected_object_revision: revision,
  expected_mesh_revision: revision.optional(),
  new_name: nameSchema.optional(),
  retire_source: z.boolean().default(false),
  operation_id: z.string().regex(/^[A-Za-z0-9_-]{1,64}$/),
  expected_session_id: z.uuid(),
  actions: z.array(z.discriminatedUnion("type", [
    z.strictObject({ type: z.literal("move"), modifier_name: nameSchema, index: z.number().int().min(0).max(15) }),
    z.strictObject({ type: z.literal("enable"), modifier_name: nameSchema, enabled: z.boolean() }),
    z.strictObject({ type: z.literal("remove"), modifier_name: nameSchema }),
    z.strictObject({ type: z.literal("replace"), modifier_name: nameSchema, definition }),
    z.strictObject({ type: z.literal("apply"), through_modifier: nameSchema })
  ])).min(1).max(16)
}).superRefine((value, ctx) => {
  const applyCount = value.actions.filter(action => action.type === "apply").length;
  if (applyCount > 1 || (applyCount === 1) !== (value.expected_mesh_revision !== undefined)) {
    ctx.addIssue({ code: "custom", path: ["expected_mesh_revision"], message: "Apply one prefix with the current mesh revision." });
  }
  if (applyCount === 0 && value.retire_source) {
    ctx.addIssue({ code: "custom", path: ["retire_source"], message: "Only an apply action can retire the source." });
  }
  if (applyCount === 0 && value.new_name !== undefined) {
    ctx.addIssue({ code: "custom", path: ["new_name"], message: "Only an apply action creates a new object." });
  }
});

export const manageTool: ToolDefinition = {
  name: "blender_manage_modifiers", title: "Manage a bounded Blender modifier stack",
  description: "Move, enable, remove or replace named modifiers in one transaction. Applying an enabled prefix writes a new object and preserves the remaining stack. Requires current revisions and a bridge session.",
  operation: "manage_modifiers", inputSchema: manageSchema, outputSchema: commonOutputSchema,
  annotations: destructiveAnnotations, readOnly: false,
  text: result => textFromObject("Modifier stack updated", result)
};
