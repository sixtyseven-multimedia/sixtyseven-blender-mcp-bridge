// Collects the facts for the engine from the current source tree.
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import {
  hashReferenceFiles, loadGaps, loadGolden, loadInventory, loadLimits, loadManifest, loadRules, loadVectors
} from "./data.js";
import type { Facts } from "./engine.js";
import { observeAll, openSession } from "./harness.js";

export const collectFacts = async (): Promise<Facts> => {
  const vectors = loadVectors();
  const inventory = loadInventory();
  const session = await openSession();
  try {
    const observations = await observeAll(session, vectors);

    const originalVerdicts = new Map<string, boolean>();
    const originalIssues: Facts["originalIssues"] = new Map();
    const projectionOutputs = new Map<string, unknown>();
    for (const vector of vectors) {
      const definition = TOOL_DEFINITIONS.find((d) => d.operation === vector.tool);
      const original = definition?.inputSchema.safeParse(vector.args);
      originalVerdicts.set(vector.id, original?.success ?? false);
      if (original && !original.success)
        originalIssues.set(
          vector.id,
          original.error.issues.map((issue) => ({
            code: issue.code ?? "unknown",
            path: issue.path.join("."),
            ...(issue.code === "unrecognized_keys" ? { keys: issue.keys } : {})
          }))
        );
      if (inventory.projectedTools.includes(vector.tool) && vector.expect === "accept") {
        const parsed = await session.registered.get(vector.tool)?.safeParseAsync(structuredClone(vector.args));
        projectionOutputs.set(vector.id, parsed?.success ? parsed.data : undefined);
      }
    }

    const requiredProbes = new Map<string, boolean>();
    for (const tool of inventory.projectedTools) {
      for (const [variant, fields] of Object.entries(inventory.tools[tool]!.variants)) {
        const minimum = vectors.find((v) => v.id === `${tool}/positive/${variant}.min`);
        for (const [field, spec] of Object.entries(fields)) {
          if (spec !== "required" || !minimum) continue;
          const rest = Object.fromEntries(Object.entries(minimum.args).filter(([key]) => key !== field));
          requiredProbes.set(`${tool}|${variant}|${field}`, !(await session.call(tool, rest)).reached);
        }
      }
    }

    return {
      tools: session.tools,
      vectors,
      observations,
      originalVerdicts,
      originalIssues,
      projectionOutputs,
      requiredProbes,
      runtimeSchemas: session.runtimeSchemas,
      inventory,
      limits: loadLimits(),
      rules: loadRules(),
      gaps: loadGaps(),
      golden: loadGolden(),
      manifest: loadManifest(),
      fileHashes: hashReferenceFiles()
    };
  } finally {
    await session.close();
  }
};
