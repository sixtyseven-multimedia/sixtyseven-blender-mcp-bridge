import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdir, mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const blenderBinary = process.env.BLENDER_BIN;
assert.ok(blenderBinary, "Set BLENDER_BIN to Blender 5.3.");
const project = await mkdtemp(join(tmpdir(), "typography-protocol-"));
const profile = join(project, "factory");
await mkdir(profile);
await mkdir(join(project, "svg"));
await writeFile(join(project, "svg", "ring.svg"), '<svg width="100mm" height="100mm" viewBox="0 0 100 100"><path fill-rule="evenodd" d="M0 0H100V100H0Z M25 25H75V75H25Z"/></svg>');
const token = randomBytes(32).toString("hex");
const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith("BLENDER_")));
const launcher = fileURLToPath(new URL("./isolated-stdio-blender.py", import.meta.url));
const blender = spawn(blenderBinary, ["--background", "--gpu-backend", "opengl", "--factory-startup",
  "--disable-autoexec", "--python-exit-code", "1", "--python", launcher, "--", project], {
  env: { ...env, BLENDER_USER_RESOURCES: profile, TYPOGRAPHY_QS_TOKEN: token },
  stdio: ["ignore", "ignore", "inherit"], windowsHide: true
});
let failure;
blender.once("error", error => { failure = error; });
const client = new Client({ name: "typography-local-e2e", version: "1" });
try {
  let port;
  for (let attempt = 0; attempt < 160 && blender.exitCode === null && !failure; attempt++) {
    try {
      port = Number(await readFile(join(project, "port"), "ascii"));
      if (port) break;
    } catch (error) {
      if (error.code !== "ENOENT") throw error;
    }
    await delay(100);
  }
  assert.ok(Number.isInteger(port) && port > 0 && port !== 8765, failure?.message ?? "No isolated endpoint");
  await client.connect(new StdioClientTransport({
    command: process.execPath, args: [fileURLToPath(new URL("../../../dist/stdio.js", import.meta.url))], stderr: "pipe",
    env: { ...env, BLENDER_PREVIEW_UI: "on", BLENDER_BRIDGE_URL: "http://127.0.0.1:" + port, BLENDER_BRIDGE_TOKEN: token }
  }));
  const listed = await client.listTools();
  assert.equal(listed.nextCursor, undefined);
  assert.equal(listed.tools.length, 64);
  assert.equal(new Set(listed.tools.map(tool => tool.name)).size, 64);
  const bytes = Buffer.byteLength(JSON.stringify({ tools: listed.tools }));
  assert.ok(bytes < 210000);
  async function call(name, args) {
    const reply = (await client.callTool({ name, arguments: args })).structuredContent;
    assert.ok(reply?.ok, JSON.stringify(reply));
    return reply.result;
  }
  const status = await call("blender_get_status", {});
  assert.equal(status.protocol_version, "1.3.0");
  assert.ok(!status.blend_filepath);
  const text = await call("blender_create_text", { name: "Lettering", text: "Rock’n’Rolla 67", size: 0.1,
    result: "curve", fit_width: 0.4, extrude: 0.005, bevel_depth: 0.001 });
  const converted = await call("blender_convert_to_mesh", { name: text.name,
    expected_revision: text.revision, new_name: "Lettering mesh" });
  const svg = await call("blender_import_svg", { name: "Ring", path: "svg/ring.svg", mode: "mesh", extrude: 0.005 });
  assert.equal(svg.objects.length, 1);
  const skills = await call("blender_list_skills", {});
  assert.equal(skills.skills.filter(skill => skill.status === "ready").length, 13);
  assert.ok(!skills.skills.some(skill => skill.name === "typography-and-lettering"));
  console.log(JSON.stringify({ protocol: status.protocol_version, tools: listed.tools.length, bytes,
    availableSkills: skills.skills.length, text: converted.counts, svg: svg.objects[0].counts }, null, 2));
} finally {
  await client.close();
  await writeFile(join(project, "stop.request"), "", { flag: "a" });
  for (let attempt = 0; attempt < 100 && blender.exitCode === null && !failure; attempt++) await delay(40);
  if (blender.exitCode === null && !failure) blender.kill();
}
