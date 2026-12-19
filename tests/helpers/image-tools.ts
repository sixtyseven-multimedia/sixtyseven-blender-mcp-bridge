import { readFileSync } from "node:fs";

const historical = JSON.parse(readFileSync(new URL("../fixtures/preview/image-tool-output-schemas.json", import.meta.url), "utf8")) as Record<string, unknown>;

/** Mirrors MODEL_IMAGE_TOOLS in src/tools/register-tools.ts. */
export const IMAGE_TOOLS: readonly string[] = ["blender_render_preview", "blender_show_preview", "blender_get_export"];

/**
 * Image tools publish no outputSchema, so ChatGPT's code mode keeps their image content items.
 * Assert that, then put back the schema they published before (fixture taken from the 37d76a2
 * build), so the historical catalog comparisons and fingerprints keep guarding every other part
 * of the publication. The SDK writes outputSchema as the last key of a raw tool definition.
 */
export function restoreImageToolSchemas<T extends { name: string }>(tools: T[]): T[] {
  return tools.map((tool) => {
    if (!IMAGE_TOOLS.includes(tool.name)) return tool;
    if ("outputSchema" in tool) throw new Error(`${tool.name}: image tool publishes an outputSchema`);
    return { ...tool, outputSchema: structuredClone(historical[tool.name]) };
  });
}
