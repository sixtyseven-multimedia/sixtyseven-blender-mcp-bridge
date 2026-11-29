// T30: Das destruktive Demo-Skript verändert nur die vorgesehene Wegwerfszene.
// Echtes Skript, echter STDIO-Einstieg (vorher "npm run build"), Mock-Bridge, die alle Aufträge mitschreibt.
import { spawn } from "node:child_process";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { baseEnv, createVault, ROOT, type Vault } from "../helpers/stdio.js";

const BLEND = "szenen/wegwerf-ABC12345.blend";
const MARKER = "BRIDGE_WEGWERF_ABC12345";
const READ_ONLY = new Set(["get_status", "get_scene_summary"]);

interface Scene {
  status: Record<string, unknown>;
  objects: string[];
  truncated: boolean;
}

const validScene = (): Scene => ({
  status: { project_root_configured: true, blend_filepath: BLEND, has_unsaved_changes: false, object_count: 3 },
  objects: [MARKER, "CodexLiveCube.001", "CodexLiveCamera"],
  truncated: false
});

let vault: Vault;
let tokenFile: string;
beforeEach(() => {
  vault = createVault();
  tokenFile = vault.file(vault.folder("demo"));
});
afterEach(() => {
  vault.cleanup();
});

const runDemo = async (scene: (statusCall: number) => Scene, extra: Record<string, string> = {}) => {
  const operations: { operation: string; args: Record<string, unknown> }[] = [];
  let statusCalls = 0;
  let current = scene(1);
  const server = http.createServer((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => {
      const body = JSON.parse(Buffer.concat(chunks).toString("utf8")) as { request_id: string; operation: string; args: Record<string, unknown> };
      operations.push({ operation: body.operation, args: body.args });
      // Erster get_status ist die Anzeige/Eingangsprüfung; jeder weitere kann eine andere Datei melden.
      if (body.operation === "get_status") current = scene(++statusCalls);
      const result =
        body.operation === "get_status"
          ? current.status
          : body.operation === "get_scene_summary"
            ? { objects: current.objects.map((name) => ({ name })), truncated: current.truncated, matching_objects: current.objects.length }
            : { name: "Mock", relative_path: "x.blend" };
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ ok: true, request_id: body.request_id, result, warnings: [] }));
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const env = baseEnv({
    BLENDER_BRIDGE_TOKEN_FILE: tokenFile,
    BLENDER_BRIDGE_URL: `http://127.0.0.1:${(server.address() as AddressInfo).port}`,
    BLENDER_THROWAWAY_CONFIRM: "1",
    BLENDER_THROWAWAY_BLEND: BLEND,
    ...extra
  });
  // Eigenes Arbeitsverzeichnis, damit die Vorschaudatei nicht im Projekt landet.
  const proc = spawn(process.execPath, [join(ROOT, "node_modules/tsx/dist/cli.mjs"), join(ROOT, "scripts/use_live_mcp.ts")], {
    env,
    cwd: vault.folder("arbeit"),
    stdio: ["ignore", "pipe", "pipe"]
  });
  let output = "";
  proc.stdout.on("data", (c: Buffer) => (output += c.toString()));
  proc.stderr.on("data", (c: Buffer) => (output += c.toString()));
  const code = await new Promise<number | null>((resolve) => proc.on("close", resolve));
  server.closeAllConnections();
  server.close();
  return { code, output, writes: operations.filter((o) => !READ_ONLY.has(o.operation)) };
};

const change = (mutate: (scene: Scene) => void) => {
  const scene = validScene();
  mutate(scene);
  return () => scene;
};

describe("live demo throwaway scene gate", () => {
  it("T30 runs completely in a valid throwaway scene and deletes only exact verified names", async () => {
    const run = await runDemo(() => validScene());
    expect(run.output).not.toContain("Not the intended throwaway scene");
    expect(run.code, run.output).toBe(0);
    expect(run.writes[0]).toEqual({ operation: "delete_objects", args: { names: ["CodexLiveCube.001", "CodexLiveCamera"] } });
    expect(run.writes.map((w) => w.operation)).toContain("save_copy");
  }, 60000);

  const refusals: [string, (statusCall: number) => Scene, Record<string, string>, string][] = [
    ["WS1 switch missing", () => validScene(), { BLENDER_THROWAWAY_CONFIRM: "0" }, "WS1"],
    ["WS1 name pattern", () => validScene(), { BLENDER_THROWAWAY_BLEND: "jukebox_radio.blend" }, "WS1"],
    ["WS2 other folder, same file name", change((s) => (s.status.blend_filepath = "andere/wegwerf-ABC12345.blend")), {}, "WS2"],
    ["WS2 no project root", change((s) => (s.status.project_root_configured = false)), {}, "WS2"],
    ["WS3 unsaved changes", change((s) => (s.status.has_unsaved_changes = true)), {}, "WS3"],
    ["WS4 marker missing", change((s) => { s.objects = ["CodexLiveCube"]; s.status.object_count = 1; }), {}, "WS4"],
    ["WS4 truncated list", change((s) => (s.truncated = true)), {}, "WS4"],
    ["WS5 foreign object", change((s) => { s.objects.push("Jukebox"); s.status.object_count = 4; }), {}, "WS5"],
    ["WS5 prefix only", change((s) => { s.objects.push("CodexLiveCubeMeinWerk"); s.status.object_count = 4; }), {}, "WS5"],
    ["WS6 objects in other scenes", change((s) => (s.status.object_count = 9)), {}, "WS6"]
  ];

  it.each(refusals)("T30 refuses with no writing call: %s", async (_label, scene, extra, condition) => {
    const run = await runDemo(scene, extra);
    expect(run.writes).toEqual([]);
    expect(run.output).toContain(`condition ${condition}`);
    expect(run.code).not.toBe(0);
  }, 60000);

  it("T30 does not delete when the file changes between the first check and the deletion", async () => {
    const other = validScene();
    other.status.blend_filepath = "jukebox_radio.blend";
    const run = await runDemo((statusCall) => (statusCall >= 2 ? other : validScene()));
    expect(run.writes).toEqual([]);
    expect(run.output).toContain("condition WS2");
  }, 60000);
});
