import { Buffer } from "node:buffer";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import type { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { CallToolResultSchema, ListToolsResultSchema } from "@modelcontextprotocol/sdk/types.js";
import { connectStdio } from "./lib/stdio-client.js";
import { expectationFrom, verifyThrowawayScene, type ReadTool } from "./lib/throwaway-scene.js";

// ACHTUNG: Dieses Skript verändert die geöffnete Szene und löscht eigene Objekte. Es läuft nur in der
// vorgesehenen Wegwerfszene (BLENDER_THROWAWAY_CONFIRM=1 und BLENDER_THROWAWAY_BLEND=<…/wegwerf-KENNUNG.blend>).
const previewPath = join(process.cwd(), "dist", "live-preview.jpg");
const blendRelativePath = `dist/live-codex-demo-${new Date().toISOString().replace(/[:.]/g, "-")}.blend`;

type ToolResult = {
  content?: Array<{ type: string; text?: string; data?: string; mimeType?: string }>;
  structuredContent?: unknown;
};

let client: Client;

const callTool = async (name: string, args: Record<string, unknown>): Promise<ToolResult> => {
  const result = await client.request(
    {
      method: "tools/call",
      params: {
        name,
        arguments: args
      }
    },
    CallToolResultSchema
  );
  const firstText = result.content.find((item) => item.type === "text")?.text;
  console.log(`${name}: ${firstText ?? "ok"}`);
  return result as ToolResult;
};

const main = async (): Promise<void> => {
  // WS1 vor jedem Verbindungsaufbau.
  const expected = expectationFrom(process.env);
  client = await connectStdio("blender-chatgpt-live-demo");
  try {
    await run(expected);
  } finally {
    await client.close();
  }
};

const run = async (expected: ReturnType<typeof expectationFrom>): Promise<void> => {
  const tools = await client.request({ method: "tools/list", params: {} }, ListToolsResultSchema);
  console.log(`connected: ${tools.tools.length} tools available`);

  const read: ReadTool = (name, args) => callTool(name, args);
  const present = await verifyThrowawayScene(read, expected, true);
  if (present.length > 0) {
    // Unmittelbar vor dem Löschen erneut prüfen; gelöscht werden nur die exakten, geprüften Namen.
    const staleNames = await verifyThrowawayScene(read, expected, false);
    await callTool("blender_delete_objects", {
      names: staleNames
    });
  }

  await callTool("blender_create_primitive", {
    primitive_type: "cube",
    name: "CodexLiveCube",
    location: [0, 0, 1],
    rotation_euler: [0, 0, 0.4],
    scale: [1.6, 1.6, 1.6],
    name_conflict: "unique"
  });
  await callTool("blender_create_or_update_material", {
    material_name: "CodexLiveBlue",
    base_color: [0.1, 0.35, 0.95, 1],
    metallic: 0.1,
    roughness: 0.42
  });
  await callTool("blender_assign_material", {
    object_name: "CodexLiveCube",
    material_name: "CodexLiveBlue",
    replace_existing: true
  });
  await callTool("blender_create_light", {
    name: "CodexLiveKeyLight",
    light_type: "area",
    location: [3, -4, 5],
    energy: 450,
    color: [1, 0.95, 0.9],
    size: 4
  });
  await callTool("blender_create_or_update_camera", {
    camera_name: "CodexLiveCamera",
    location: [4, -6, 4],
    rotation_euler: [1.1, 0, 0.58],
    lens_mm: 35,
    set_active: true
  });
  await callTool("blender_set_world", {
    color: [0.025, 0.03, 0.04],
    strength: 0.8
  });

  const preview = await callTool("blender_render_preview", {
    width: 512,
    height: 512,
    samples: 8,
    format: "jpeg",
    quality: 88
  });
  const image = preview.content?.find((item) => item.type === "image" && item.data);
  if (image?.data) {
    await mkdir(dirname(previewPath), { recursive: true });
    await writeFile(previewPath, Buffer.from(image.data, "base64"));
    console.log(`preview saved: ${previewPath}`);
  }

  await callTool("blender_get_scene_summary", {
    max_objects: 20
  });
  await callTool("blender_save_copy", {
    relative_path: blendRelativePath,
    compress: true,
    create_directories: true
  });
  console.log(`blend saved: ${join(process.cwd(), blendRelativePath)}`);
};

main().catch((error: unknown) => {
  console.error(error);
  process.exitCode = 1;
});
