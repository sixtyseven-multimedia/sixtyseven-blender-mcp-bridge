import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { describe, expect, it } from "vitest";
import { projectedInputs } from "../../src/tools/input-publication.js";
import { editMeshSchema } from "../../src/bridge/mesh-schemas.js";
import { addModifierSchema } from "../../src/bridge/schemas.js";
import { loadConfig } from "../../src/config.js";
import { effectiveTools } from "../../src/tools/register-tools.js";

const root = new URL("../../", import.meta.url);
const require = createRequire(import.meta.url);

// Update these pins only after a documented S2 review of the schema sources,
// their local dependency closure and the resolved Zod version.
const reviewedSources = {
  "src/bridge/schemas.ts": "f50172f2c44b90bdaccc3c342fa884f68e4afd3d0b0b7e65e2dd28b467bf25d7",
  "src/tools/preview-limits.ts": "6fcd9226812dc24fe77c4b85586439b0f0706e14290e7e86b89eb25339f50db4",
  "src/bridge/h8-fields.ts": "87eba0b3291e28eb9ab69c3cc48db8a44be11f47e67c95f251645ae32d4d4a8a",
  "src/bridge/mesh-schemas.ts": "223c7156d3cbcd9fc2b9fc43b9f0bb930d94bd7d055dd8c40e96df480049efc6"
};
const reviewedZod = {
  version: "4.6.7",
  integrity: "sha512-g8W2D2kU6a8untc053fX1uVBKzM7yqAxW/3zwk83+6RyF2+SKOuV+c0wBDhUwzV1PaGapmZH+rmcUzPf+3CGwg=="
};
const reviewedSchemas = {
  blender_add_modifier: addModifierSchema,
  blender_edit_mesh: editMeshSchema
};

describe("S2 schema review", () => {
  it.each(Object.entries(reviewedSources))("pins the reviewed source %s", (path, expected) => {
    const source = readFileSync(new URL(path, root), "utf8").replaceAll("\r\n", "\n");
    const actual = createHash("sha256").update(source).digest("hex");
    expect(actual, "Review the changed schema and its local dependencies against the S2 positive list before updating the hash.").toBe(expected);
  });

  it("pins the locked and installed Zod release", () => {
    const lock = JSON.parse(readFileSync(new URL("package-lock.json", root), "utf8")) as {
      packages: Record<string, unknown>;
    };
    const installed = JSON.parse(readFileSync(require.resolve("zod/package.json"), "utf8")) as { version: string };
    expect(lock.packages["node_modules/zod"]).toMatchObject(reviewedZod);
    expect(installed.version).toBe(reviewedZod.version);
  });

  it.each(["off", "on"])("pins the exact projected tools and their original schemas with preview %s", (mode) => {
    const config = loadConfig({
      BLENDER_BRIDGE_TOKEN: "FANTASIE_test_token_0123456789_abcdefghijklmnop",
      BLENDER_PREVIEW_UI: mode
    });
    expect([...projectedInputs.keys()].sort()).toEqual(Object.keys(reviewedSchemas).sort());
    const projected = effectiveTools(config).filter(({ name }) => projectedInputs.has(name));
    expect(projected.map(({ name }) => name).sort()).toEqual(Object.keys(reviewedSchemas).sort());
    for (const [name, schema] of Object.entries(reviewedSchemas)) {
      expect(projectedInputs.get(name), name).toBe(schema);
      expect(projected.find((tool) => tool.name === name)?.inputSchema, name).toBe(schema);
    }
  });
});
