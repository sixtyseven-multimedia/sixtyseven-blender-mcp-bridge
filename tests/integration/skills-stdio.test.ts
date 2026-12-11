import { createHash } from "node:crypto";
import { afterEach, expect, it } from "vitest";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { baseEnv, startChild, startMockBridge, TOKEN, type Child } from "../helpers/stdio.js";

let child: Child | undefined;
let scratch: string | undefined;
afterEach(async () => {
  child?.kill();
  await child?.exited(3000);
  if (scratch) rmSync(scratch, { recursive: true, force: true });
  scratch = undefined;
});

it("publishes 61 tools and serves skill bytes without contacting the bridge", async () => {
  const bridge = await startMockBridge();
  try {
    child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url, BLENDER_PREVIEW_UI: "off" }));
    const init = await child.initialize();
    expect(String(init.result?.instructions)).toContain("Optional guidance is available through blender_list_skills;");
    child.send({ jsonrpc: "2.0", id: "catalog", method: "tools/list", params: {} });
    const catalog = (await child.reply("catalog")).result?.tools as { name: string }[];
    expect(catalog).toHaveLength(61);
    // Preserve field and tool order on the raw MCP result.
    const added = JSON.parse(readFileSync("tests/reference/skill-tools.json", "utf8")) as unknown[];
    expect(catalog.slice(-2)).toStrictEqual(added);
    // Raw catalog fingerprint with preview disabled and Analyze Geometry checks.
    expect(createHash("sha256").update(JSON.stringify(catalog.slice(0, -2).filter(tool => tool.name !== "blender_measure"))).digest("hex"))
      .toBe("71ebec43087378c4ad44c8ab9f8eaf67b1c9979d3f8dabd683cf0e3b2fe64013");

    child.call("list", "blender_list_skills", {});
    const listed = (await child.reply("list")).result!;
    const listing = listed.structuredContent?.result as { skills: { name: string; status: string; package_sha256: string }[] };
    expect(listing.skills.map(({ status }) => status)).toEqual(["ready", "ready", "ready", "ready", "ready"]);
    expect(listed.content).toEqual([{ type: "text", text: JSON.stringify(listing) }]);

    const skill = listing.skills[0]!;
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
    expect(child.stderrText()).not.toContain("AUDIT-MARKER-472");
    expect(child.stderrText()).not.toContain("Start with `blender_select_elements`");
  } finally {
    child?.kill();
    await bridge.close();
  }
});

it("omits the hint and keeps the catalog when a local block disables all skills", async () => {
  child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_PREVIEW_UI: "on",
    BLENDER_SKILLS_BLOCKLIST: "bridge-basics" }));
  const init = await child.initialize();
  expect(String(init.result?.instructions)).toHaveLength(393);
  child.send({ jsonrpc: "2.0", id: "catalog", method: "tools/list", params: {} });
  const catalog = (await child.reply("catalog")).result?.tools as { name: string }[];
  expect(catalog).toHaveLength(62);
  // Raw catalog fingerprint with preview enabled and Analyze Geometry checks.
  expect(createHash("sha256").update(JSON.stringify(catalog.slice(0, -2).filter(tool => tool.name !== "blender_measure"))).digest("hex"))
    .toBe("c38e64e5822bbfbd21f1fb7b1b7b916d564bdf08f35d9c9b387017387a723def");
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
});

it("refuses malformed blocklist config before protocol stdout without logging raw values", async () => {
  const marker = "RAW-MARKER-472";
  child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_SKILLS_BLOCKLIST: marker }));
  expect(await child.exited(6000)).toBe(1);
  expect(child.stdoutText()).toBe("");
  expect(child.logs()).toContainEqual(expect.objectContaining({ event: "config_refused",
    reason: "skills_blocklist_syntax", setting: "BLENDER_SKILLS_BLOCKLIST" }));
  expect(child.stderrText()).not.toContain(marker);
});
