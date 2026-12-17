import { restoreImageToolSchemas } from "../helpers/image-tools.js";
import { createHash } from "node:crypto";
import { afterEach, expect, it } from "vitest";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { baseEnv, startChild, startMockBridge, TOKEN, type Child } from "../helpers/stdio.js";

const previousCatalog = <T extends {name: string}>(tools: T[]) => tools
  .filter(tool => !["blender_list_files", "blender_manage_file", "blender_manage_scenes", "blender_purge_orphans", "blender_scene_controls", "blender_inspect_blend", "blender_append", "blender_start_export", "blender_get_export", "blender_cancel_export", "blender_get_animation", "blender_edit_animation", "blender_evaluate_animation", "blender_measure", "blender_create_text", "blender_import_svg"].includes(tool.name))
  .map(tool => {
    if (!["blender_show_preview", "blender_render_preview"].includes(tool.name)) return tool;
    const old = structuredClone(tool) as T & { inputSchema: {properties: Record<string,unknown>},
      outputSchema: {properties: {result:{properties:{cells:{maxItems:number,items:{properties:Record<string,{enum:string[]}>}}}},
        error:{properties:{code:{enum:string[]},message:{enum:string[]}}}}}};
    delete old.inputSchema.properties.frames;
    if (tool.name === "blender_show_preview") {
      // share_with_model (opt-in shared image) postdates this fingerprint.
      delete old.inputSchema.properties.share_with_model;
      // The render gallery (gallery, slot, label) postdates this fingerprint as well.
      for (const field of ["gallery", "slot", "label"]) delete old.inputSchema.properties[field];
      (old as {description?: string}).description = "Render a JPEG preview in an interactive UI with a 256 KiB budget. Sharing with the model requires a user click and a subsequent message. Use blender_render_preview for native MCP image output or clients without a UI.";
      const { result, error } = old.outputSchema.properties;
      result.properties.cells.maxItems = 4;
      delete result.properties.cells.items.properties.frame;
      result.properties.cells.items.properties.view!.enum.splice(7);
      for (const field of [error.properties.code, error.properties.message]) {
        const first = field.enum.indexOf(field === error.properties.code ? "ANIMATION_FOREIGN" : "Foreign animation is read-only.");
        field.enum.splice(first, 8);
      }
    }
    return old;
  })
  .map(tool => tool.name === "blender_convert_to_mesh" ? {
    ...tool, title: "Convert swept curve",
    description: "Create new mesh from bounded evaluated swept curve; source unchanged. Requires revision."
  } : tool);

let child: Child | undefined;
let scratch: string | undefined;
afterEach(async () => {
  child?.kill();
  await child?.exited(3000);
  if (scratch) rmSync(scratch, { recursive: true, force: true });
  scratch = undefined;
});

it("publishes 79 tools and serves skill bytes without contacting the bridge", async () => {
  const bridge = await startMockBridge();
  try {
    child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url, BLENDER_PREVIEW_UI: "off" }));
    const init = await child.initialize();
    expect(String(init.result?.instructions)).toContain("Optional guidance is available through blender_list_skills;");
    child.send({ jsonrpc: "2.0", id: "catalog", method: "tools/list", params: {} });
    const catalog = restoreImageToolSchemas((await child.reply("catalog")).result?.tools as { name: string }[]);
    expect(catalog).toHaveLength(79);
    // Preserve field and tool order on the raw MCP result.
    const added = JSON.parse(readFileSync("tests/reference/skill-tools.json", "utf8")) as unknown[];
    expect(catalog.slice(-2)).toStrictEqual(added);
    // Raw catalog fingerprint with preview disabled and Analyze Geometry checks.
    expect(createHash("sha256").update(JSON.stringify(previousCatalog(catalog.slice(0, -2)))).digest("hex"))
      .toBe("348917b7cbf2c1c85980dde1f0174aaba605ccb7d09cb36fe601e6b86d1b435d");

    child.call("list", "blender_list_skills", {});
    const listed = (await child.reply("list")).result!;
    const listing = listed.structuredContent?.result as { skills: { name: string; status: string; package_sha256: string }[] };
    expect(listing.skills.map(({ status }) => status)).toEqual(Array(19).fill("ready"));
    expect(listing.skills).toContainEqual(expect.objectContaining({ name: "blender-bridge-scripting", status: "ready" }));
    expect(listing.skills).toContainEqual(expect.objectContaining({ name: "modeling-core", status: "ready", package_sha256: "0ffb15041a38bf0b44fbc7324de8625a0b0dd4e97f63776cb1b74b5aa0182072" }));
    expect(listed.content).toEqual([{ type: "text", text: JSON.stringify(listing) }]);

    const skill = listing.skills.find(({ name }) => name === "bridge-basics")!;
    child.call("get", "blender_get_skill", { name: skill.name, expected_package_sha256: skill.package_sha256 });
    const result = (await child.reply("get")).result!;
    const content = readFileSync("skills/bridge-basics/SKILL.md", "utf8");
    expect(result.structuredContent?.result).toMatchObject({ name: skill.name, path: "SKILL.md", content });
    expect(result.content).toEqual([{ type: "text", text: content }]);

    child.call("sdk", "blender_get_skill", { name: 7 });
    child.call("form", "blender_get_skill", { name: skill.name, path: "../AUDIT-MARKER-472" });
    child.call("wrong", "blender_get_skill", { name: skill.name, expected_package_sha256: "0".repeat(64) });
    const sdkError = (await child.reply("sdk")).result;
    expect(sdkError).toMatchObject({ isError: true });
    expect(sdkError?.structuredContent).toBeUndefined();
    expect((await child.reply("form")).result?.structuredContent).toMatchObject({ ok: false, error: { code: "VALIDATION_ERROR" } });
    expect((await child.reply("wrong")).result?.structuredContent).toMatchObject({ ok: false, error: { code: "SKILL_VERSION_MISMATCH" } });
    expect(bridge.requests).toHaveLength(0);
    expect(child.stderrText()).toContain("skill_get");
    const audit = child.stderrText().split("\n").find(line => line.includes("skill_get") && line.includes(skill.package_sha256));
    expect(audit).toContain('"path":"SKILL.md"');
    expect(audit).toContain('"version":');
    expect(child.stderrText()).not.toContain("AUDIT-MARKER-472");
    expect(child.stderrText()).not.toContain("Start with `blender_select_elements`");
  } finally {
    child?.kill();
    await bridge.close();
  }
});

it("omits the hint and keeps the catalog when a local block disables all skills", async () => {
  child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_PREVIEW_UI: "on",
    BLENDER_SKILLS_BLOCKLIST: (JSON.parse(readFileSync("dist/skills/index.json", "utf8")) as { packages: { name: string }[] }).packages.map(({ name }) => name).join(",") }));
  const init = await child.initialize();
  expect(String(init.result?.instructions)).toHaveLength(393);
  child.send({ jsonrpc: "2.0", id: "catalog", method: "tools/list", params: {} });
  const catalog = restoreImageToolSchemas((await child.reply("catalog")).result?.tools as { name: string }[]);
  expect(catalog).toHaveLength(80);
  // Raw catalog fingerprint with preview enabled and Analyze Geometry checks.
  expect(createHash("sha256").update(JSON.stringify(previousCatalog(catalog.slice(0, -2)))).digest("hex"))
    .toBe("065368c2f8ec1e77394ddb402f4159ae3ce767d7458b73ea95203de2cfbe9d91");
  child.call("blocked", "blender_get_skill", { name: "bridge-basics" });
  expect((await child.reply("blocked")).result?.structuredContent).toMatchObject({ error: { code: "SKILL_BLOCKED" } });
});

it("returns the global index error over STDIO without opening a bridge", async () => {
  mkdirSync(".tmp", { recursive: true });
  scratch = mkdtempSync(join(".tmp", "stdio-no-skill-index-"));
  cpSync("dist", join(scratch, "dist"), { recursive: true, filter: (source) => !source.endsWith("index.json") });
  cpSync("package.json", join(scratch, "package.json"));
  child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_PREVIEW_UI: "off",
    BLENDER_BRIDGE_URL: "http://127.0.0.1:1" }), { entry: join(scratch, "dist", "stdio.js") });
  expect(String((await child.initialize()).result?.instructions)).toHaveLength(393);
  child.call("list", "blender_list_skills");
  expect((await child.reply("list")).result?.structuredContent?.result).toEqual({
    catalog_status: "index_invalid", reason: "index_invalid", skills: []
  });
  child.call("get", "blender_get_skill", { name: "bridge-basics" });
  expect((await child.reply("get")).result?.structuredContent).toMatchObject({ error: { code: "SKILL_UNAVAILABLE" } });
}, 45_000);

it("refuses malformed blocklist config before protocol stdout without logging raw values", async () => {
  const marker = "RAW-MARKER-472";
  child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_SKILLS_BLOCKLIST: marker }));
  expect(await child.exited(6000)).toBe(1);
  expect(child.stdoutText()).toBe("");
  expect(child.logs()).toContainEqual(expect.objectContaining({ event: "config_refused",
    reason: "skills_blocklist_syntax", setting: "BLENDER_SKILLS_BLOCKLIST" }));
  expect(child.stderrText()).not.toContain(marker);
});
