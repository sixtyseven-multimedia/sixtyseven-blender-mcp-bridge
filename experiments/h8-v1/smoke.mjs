import { strict as assert } from "node:assert";
import { mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const recorder = fileURLToPath(new URL("./recorder.ts", import.meta.url));
const evidence = new URL("../../.tmp/h8-v1/", import.meta.url);
await mkdir(evidence, { recursive: true });

for (const size of [39, 62]) {
  const client = new Client({ name: "v1-technical-smoke", version: "0.1.0" });
  try {
    await client.connect(new StdioClientTransport({
      command: process.execPath,
      args: ["--import", "tsx", recorder, String(size)]
    }));
    const catalog = await client.listTools();
    const snapshot = JSON.stringify(catalog);
    assert.equal(catalog.tools.length, size);
    assert.equal(catalog.tools.some((tool) => tool.name === "blender_show_preview"), false);
    await writeFile(new URL("tools-list-" + size + ".json", evidence), snapshot);
    const call = (name, args) => client.callTool({ name, arguments: args });
    assert.equal((await call("blender_mesh_construct", {
      name: "V1 Test Cube",
      steps: [
        { kind: "extrude", distance: 0.4 }, { kind: "scale", factor: 0.9 },
        { kind: "rotate", axis: "z", angle_deg: 15 }, { kind: "extrude", distance: 0.3 },
        { kind: "inset", thickness: 0.02 }, { kind: "bevel", width: 0.01 }
      ]
    })).isError, false);
    assert.equal((await call("blender_mesh_construct", {
      name: "V1 Test Cube", steps: [{ kind: "fill" }]
    })).isError, false);
    assert.equal((await call("blender_mesh_construct", {
      name: "V1 Test Cube", steps: [{ kind: "translate", spin_steps: 8 }]
    })).isError, true);
    if (size === 62) {
      assert.equal((await call("blender_manage_modifiers", {
        name: "V1 Test Cube",
        actions: [{ kind: "replace", modifier_name: "Existing", definition: { modifier_type: "solidify", thickness: 0.02 } }]
      })).isError, false);
    }
    console.log("V1 technical smoke", { size, bytes: Buffer.byteLength(snapshot) });
  } finally {
    await client.close();
  }
}
