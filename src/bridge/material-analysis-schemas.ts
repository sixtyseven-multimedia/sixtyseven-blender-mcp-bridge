import { z } from "zod";
import { materialNameSchema } from "./schemas.js";

export const analyzeMaterial = z.strictObject({
  target_kind: z.enum(["material", "node_group", "world", "all"]).optional(),
  target_name: materialNameSchema.optional(),
  offset: z.number().int().min(0).max(100000).optional(),
  limit: z.number().int().min(1).max(8).optional(),
  finding_limit: z.number().int().min(1).max(64).optional()
}).superRefine((args, ctx) => {
  const kind = args.target_kind ?? "material";
  if ((kind === "material" || kind === "node_group") && !args.target_name ||
    kind === "all" && args.target_name ||
    kind !== "all" && (args.limit !== undefined || args.offset !== undefined)) {
    ctx.addIssue({ code: "custom", path: ["target_name"], message: "Supply a target name or paginate all targets." });
  }
});
