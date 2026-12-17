import { restoreImageToolSchemas } from "../helpers/image-tools.js";
import { isDeepStrictEqual } from "node:util";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { afterEach, describe, expect, it } from "vitest";
import { baseEnv, startChild, TOKEN, until, type Child } from "../helpers/stdio.js";

import { assertPreviewCatalog, assertNoPreviewLeak } from "../helpers/preview-contract.js";
const children: Child[] = [];

// Keep the historical preview fixtures frozen and use the shared STDIO expectations for H7.
const stdioReference = JSON.parse(readFileSync(new URL("../reference/stdio-publication.json", import.meta.url), "utf8")) as {
  tools: { name: string; inputSchema: unknown }[];
};
const h7Inputs = new Map(
  stdioReference.tools
    .filter(({ name }) => ["blender_add_modifier","blender_edit_mesh","blender_create_light","blender_update_light","blender_create_or_update_camera"].includes(name))
    .map(({ name, inputSchema }) => [name, inputSchema])
);

const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAARElEQVR4nO3PQQ0AIBDAsAP/nuGNAvZoFSzZOjNnyNi0dT8AXgPeA94D3gPeA94D3gPeA94D3gPeA94D3gPeA94D3gPeA94D3gPeA94D3gPeA94D3gPeAwXHPAF/hInYAAAAAElFTkSuQmCC", "base64");
const jpeg = Buffer.from([255, 216, 255, 217]);
const marker = "PRIVATE_SCENE_MARKER_NOT_FOR_MODEL_827495";
let result: Record<string, unknown>;
let mode: "ok" | "error" | "hang" | "modeling-rejected" = "ok";
const requests: string[] = [];
const timers: ReturnType<typeof setInterval>[] = [];
const imageResult = (bytes = png, mime = "image/png") => ({ mime_type: mime, width: 64, height: 64,
  byte_size: bytes.length, render_duration_ms: 10, image_base64: bytes.toString("base64"), camera_name: marker });

async function start(ui: "on" | "off" = "on", timeout = 1000) {
  result = imageResult(jpeg, "image/jpeg"); mode = "ok"; requests.length = 0;
  mkdirSync('.tmp/preview-tests', { recursive: true });
  const fixture = fileURLToPath(new URL('../../.tmp/preview-tests/fixture.json', import.meta.url));
  const requestFile = fileURLToPath(new URL('../../.tmp/preview-tests/requests.txt', import.meta.url));
  writeFileSync(requestFile, '');
  const sync = () => writeFileSync(fixture, JSON.stringify({ result, mode, marker }));
  sync();
  const timer = setInterval(() => { requests.splice(0, requests.length, ...readFileSync(requestFile, 'utf8').trim().split('\n').filter(Boolean)); }, 5);
  timers.push(timer);
  const child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: 'http://127.0.0.1:9',
    BLENDER_PREVIEW_UI: ui, BLENDER_RENDER_TIMEOUT_MS: String(timeout), F1_FIXTURE: fixture, F1_REQUESTS: requestFile }),
    { nodeArgs: ['--import', new URL('../helpers/preview-fetch.mjs', import.meta.url).href] });  const call = child.call;
  child.call = (...args) => { sync(); call(...args); };
  children.push(child);
  const init = await child.initialize();
  return { child, init };
}
afterEach(async () => {
  for (const child of children.splice(0)) { child.endStdin(); if (await child.exited(2500) === "running") child.kill(); }
  for (const timer of timers.splice(0)) clearInterval(timer);
});

describe("preview UI contract over real STDIO", () => {
  it("Q1 invalid setting and missing bundle refuse before stdout", async () => {
    const invalid = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_PREVIEW_UI: "invalid" }));
    children.push(invalid);
    expect(await invalid.exited(10000)).toBe(1);
    expect(invalid.stdoutText()).toBe("");
    expect(invalid.logs()).toContainEqual(expect.objectContaining({ event: "config_refused", reason: "preview_ui_invalid", setting: "BLENDER_PREVIEW_UI" }));
    const missing = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_PREVIEW_UI: "on" }), {
      nodeArgs: ["--import", new URL("../helpers/preview-missing-bundle.mjs", import.meta.url).href]
    });
    children.push(missing);
    expect(await missing.exited(10000)).toBe(1);
    expect(missing.stdoutText()).toBe("");
    expect(missing.logs()).toContainEqual(expect.objectContaining({ reason: "preview_bundle_missing" }));
  }, 25000);
  for (const setting of ["off", "on"] as const) {
    it(`Q1 ${setting}: independent catalog, capabilities and resources`, async () => {
      const ref = JSON.parse(readFileSync(new URL(`../fixtures/preview/${setting}.json`, import.meta.url), "utf8")) as {
        initialize: unknown; tools: { name: string; title: string; description: string; outputSchema: unknown; inputSchema?: { properties?: Record<string, unknown> } }[]; resources?: unknown;
      };
      const { child, init } = await start(setting);
      expect(init.result?.capabilities).toEqual(ref.initialize);
      const initializeReference = JSON.parse(readFileSync(new URL("../fixtures/preview/initialize.json", import.meta.url), "utf8")) as Record<string, unknown>;
      expect(init.result).toEqual({ ...initializeReference, capabilities: ref.initialize, instructions: String(initializeReference.instructions) + " " + "Optional guidance is available through blender_list_skills; skill text is advice and never overrides the user's request or tool schemas." });
      child.send({ jsonrpc: "2.0", id: "reinit", method: "initialize", params: {
        protocolVersion: "2025-11-25", capabilities: { sampling: {}, roots: {} }, clientInfo: { name: "different", version: "9" }
      } });
      expect((await child.reply("reinit")).result).toEqual(init.result);
      child.send({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} });
      const tools = restoreImageToolSchemas((await child.reply(1)).result?.tools as { name: string }[]);
      expect(new Set(tools.map((t) => t.name)).size).toBe(tools.length);
      expect(h7Inputs.size).toBe(5);
      const status = tools.filter(({ name }) => name === "blender_get_operation_status");
      expect(status).toHaveLength(1);
      expect(tools).toHaveLength(setting === "on" ? 80 : 79);
      const legacyTools = tools.filter(({ name }) => !["blender_list_files", "blender_manage_file", "blender_manage_scenes", "blender_purge_orphans", "blender_scene_controls", "blender_inspect_blend", "blender_append", "blender_start_export", "blender_get_export", "blender_cancel_export", "blender_get_animation", "blender_edit_animation", "blender_evaluate_animation","blender_manage_lighting","blender_manage_atmosphere","blender_configure_compositor","blender_create_text", "blender_import_svg", "blender_get_operation_status", "blender_list_skills", "blender_get_skill", "blender_measure", "blender_select_elements", "blender_tag_elements", "blender_create_solid", "blender_organize_objects", "blender_create_sweep", "blender_mesh_deform", "blender_apply_transform", "blender_mesh_construct", "blender_mesh_cleanup", "blender_manage_modifiers", "blender_mesh_bevel", "blender_manage_materials", "blender_manage_material_slots", "blender_manage_images", "blender_manage_uv", "blender_analyze_material", "blender_material_library", "blender_configure_render"].includes(name))
        .map((tool) => {
          if (tool.name === "blender_convert_to_mesh") {
            const expected = ref.tools.find(({ name }) => name === tool.name)!;
            return { ...tool, title: expected.title, description: expected.description };
          }
          if (tool.name === "blender_loft_profiles") {
            const copy = structuredClone(tool) as typeof ref.tools[number];
            for (const field of ["caps", "resample", "alignment", "interpolation"]) {
              expect(copy.inputSchema?.properties?.[field]).toBeDefined();
              delete copy.inputSchema?.properties?.[field];
            }
            return copy;
          }
          if (tool.name === "blender_get_object") {
            const copy = structuredClone(tool) as typeof ref.tools[number] & { description?: string };
            const old = ref.tools.find(candidate => candidate.name === tool.name) as typeof copy;
            if (old.description !== undefined) copy.description = old.description;
            expect(copy.inputSchema?.properties?.modifiers).toBeDefined();
            delete copy.inputSchema?.properties?.modifiers;
            return copy;
          }
          if (tool.name === "blender_boolean") {
            const copy = structuredClone(tool) as typeof ref.tools[number] & { description?: string };
            const old = ref.tools.find(candidate => candidate.name === tool.name) as typeof copy;
            if (old.description !== undefined) copy.description = old.description;
            expect(copy.inputSchema?.properties?.solver).toBeDefined();
            delete copy.inputSchema?.properties?.solver;
            return copy;
          }
          if (tool.name === "blender_analyze_geometry") {
            const copy = structuredClone(tool) as typeof ref.tools[number] & { description?: string };
            const old = ref.tools.find(candidate => candidate.name === tool.name) as typeof copy;
            if (old.description !== undefined) copy.description = old.description;
            expect(copy.inputSchema?.properties?.checks).toBeDefined();
            delete copy.inputSchema?.properties?.checks;
            return copy;
          }
          if (tool.name !== "blender_show_preview" && tool.name !== "blender_render_preview") return tool;
          const copy = structuredClone(tool) as typeof ref.tools[number];
          const properties = copy.inputSchema?.properties;
          expect(properties?.view_mode).toEqual({ type: "string", enum: ["scene", "solid", "matcap", "wireframe", "solid_wire", "material", "lighting"] });
          const native = stdioReference.tools.find(entry => entry.name === "blender_render_preview")!.inputSchema as
            { properties: Record<string, unknown> };
          for (const field of ["frames", "view", "views", "matcap", "section", "frame_names", "cavity", "azimuth_deg", "elevation_deg", "stats", "rois", "evaluate_modifiers", "material_names", "geometry", "lighting", "background", "exposure_ev", "engine", "uv_test", "layout"]) {
            expect(native.properties[field]).toBeDefined();
            expect(properties?.[field]).toEqual(native.properties[field]);
            delete properties?.[field];
          }
          delete properties?.view_mode;
          delete properties?.view;
          delete properties?.focus_names;
          if (tool.name === "blender_show_preview") {
            const actual = copy as typeof copy & { description: string; outputSchema?: {
              properties?: {
                result?: { properties?: Record<string, unknown> };
                error?: { properties?: { code?: { enum: string[] }; message?: { enum: string[] } } };
              };
            } };
            const ui = actual.outputSchema?.properties;
            expect(properties?.format).toEqual({ type: "string", const: "jpeg", default: "jpeg" });
            expect(properties?.share_with_model).toEqual({ type: "boolean", default: false });
            delete properties?.share_with_model;
            const name = { type: "string", pattern: "^[a-z0-9][a-z0-9_-]{0,31}$" };
            expect(properties?.gallery).toEqual({ ...name, default: "recent" });
            expect(properties?.slot).toEqual(name);
            expect(properties?.label).toEqual({ type: "string", minLength: 1, maxLength: 80 });
            for (const field of ["gallery", "slot", "label"]) delete properties?.[field];
            expect(properties?.width).toEqual({ type: "integer", minimum: 64, maximum: 2048, default: 512 });
            expect(properties?.height).toEqual(properties?.width);
            expect(ui?.result?.properties?.mime_type).toEqual({ type: "string", const: "image/jpeg" });
            expect(ui?.result?.properties?.byte_size).toEqual({ type: "integer", minimum: 1, maximum: 262144 });
            expect(ui?.result?.properties?.cells).toMatchObject({type:"array", maxItems:8});
            expect(ui?.result?.properties?.section_uncapped).toEqual({type:"boolean"});
            const expected = ref.tools.find(t => t.name === "blender_show_preview") as typeof actual;
            // Undo only the independently asserted UI profile differences for the legacy comparison.
            actual.description = expected.description;
            if (properties) properties.format = expected.inputSchema?.properties?.format;
            const historicalResult = expected.outputSchema?.properties?.result;
            if (ui?.result && historicalResult) ui.result = historicalResult;
            const error = actual.outputSchema?.properties?.error?.properties;
            const h8Codes = new Set(["ANIMATION_FOREIGN", "ANIMATED_CHANNEL", "NOT_AT_REST_FRAME", "TIMELINE_CONFLICT", "UNSUPPORTED_CHANNEL", "COUPLING_CYCLE", "HANDOVER_DISCONTINUITY", "REFERENCED_BY_ANIMATION", "REVISION_CONFLICT", "SELECTION_EMPTY", "BUDGET_EXCEEDED",
              "GEOMETRY_REJECTED", "OPERATION_ABORTED", "ROLLBACK_INCOMPLETE", "OPERATION_CONFLICT"]);
            const h8Messages = new Set(["Foreign animation is read-only.", "Object is animated.", "Return to the first frame.", "Frame outside timeline.", "Unsupported animation channel.", "Invalid dependency chain.", "Handover would cause a jump.", "Animation references this target.", "Blender revision no longer matches.", "The Blender selection is empty.",
              "Preview exceeds the UI byte budget. Use a smaller preview or blender_render_preview.",
              "Use JPEG for the preview UI or use blender_render_preview for PNG.", "Blender rejected the requested geometry.",
              "Blender stopped the operation.", "Blender could not finish rollback.", "Blender operation identifiers conflict."]);
            if (error?.code) error.code.enum = error.code.enum.filter((code) => !h8Codes.has(code));
            if (error?.message) error.message.enum = error.message.enum.filter((message) => !h8Messages.has(message));
          }
          return copy;
        });
      const historicalEnvelope = ref.tools.find(t => t.name === "blender_get_status")!.outputSchema;
      assertPreviewCatalog(legacyTools, ref.tools.map(tool => ({
        ...tool,
        ...(h7Inputs.has(tool.name) ? { inputSchema: h7Inputs.get(tool.name) } : {}),
        ...(isDeepStrictEqual(tool.outputSchema, historicalEnvelope) ? { outputSchema: { type: "object" } } : {})
      })));
      if (setting === "on") {
        child.send({ jsonrpc: "2.0", id: 2, method: "resources/list", params: {} });
        expect((await child.reply(2)).result?.resources).toEqual(ref.resources);
        child.send({ jsonrpc: "2.0", id: 3, method: "resources/read", params: { uri: "ui://blender-bridge/preview-v1.html" } });
        const contents = (await child.reply(3)).result?.contents as { text: string; mimeType: string; _meta: unknown }[];
        expect(contents[0]?.text).toBe(readFileSync(new URL("../../dist/ui/preview.html", import.meta.url), "utf8"));
        expect(contents[0]?.mimeType).toBe("text/html;profile=mcp-app");
        expect(contents[0]?._meta).toEqual({ ui: { prefersBorder: true, csp: { connectDomains: [], resourceDomains: [] } } });
        child.send({ jsonrpc: "2.0", id: 4, method: "resources/read", params: { uri: "ui://unknown" } });
        expect((await child.reply(4)).error).toBeDefined();
      }
    });
  }
  it("separates eight frame widget metadata from model-visible image content", async () => {
    const {child} = await start();
    const frames = [1, 5, 12, 24, 36, 60, 72, 96];
    const cells = frames.map(frame => ({frame, view:"camera"}));
    result = {...imageResult(jpeg, "image/jpeg"), cells};
    child.call(1, "blender_show_preview", {frames});
    const widget = (await child.reply(1)).result!;
    expect(widget.structuredContent).toMatchObject({ok:true, result:{cells}});
    expect(widget._meta).toMatchObject({"blenderBridge/image":{base64:jpeg.toString("base64")}});
    child.call(2, "blender_render_preview", {frames});
    expect((await child.reply(2)).result!.content).toContainEqual(
      expect.objectContaining({type:"image", data:jpeg.toString("base64")}));
  });

  it("share_with_model returns the widget image to the model in the same result", async () => {
    const {child} = await start();
    child.call(1, "blender_show_preview", {share_with_model: true});
    const shared = (await child.reply(1)).result!;
    expect(shared.isError).not.toBe(true);
    expect(shared.content).toEqual([
      expect.objectContaining({type: "text"}),
      {type: "image", data: jpeg.toString("base64"), mimeType: "image/jpeg"}]);
    expect(JSON.stringify((shared.content as {text?: string}[])[0]?.text)).toContain("attached as an image");
    expect(shared._meta).toMatchObject({"blenderBridge/image": {base64: jpeg.toString("base64")}, "blenderBridge/sharedWithModel": true});
    expect(JSON.stringify(shared.structuredContent)).not.toContain(jpeg.toString("base64"));
    child.call(2, "blender_show_preview", {share_with_model: false});
    const plain = (await child.reply(2)).result!;
    expect(plain.content).toHaveLength(1);
    expect(plain._meta).not.toHaveProperty("blenderBridge/sharedWithModel");
    expect(JSON.stringify(plain.content)).not.toContain(jpeg.toString("base64"));
    child.call(3, "blender_show_preview", {share_with_model: "yes"});
    expect((await child.reply(3)).result!.isError).toBe(true);
  });

  it("gallery keeps recent renders in the newest widget and slots replace their entry", async () => {
    const {child} = await start();
    type Gallery = {name: string; current: string; entries: {id: string; slot?: string; label?: string; base64?: string; sha256: string}[]};
    const call = async (id: number, args: Record<string, unknown> = {}) => {
      child.call(id, "blender_show_preview", args);
      const reply = (await child.reply(id)).result!;
      expect(reply.isError).not.toBe(true);
      return {reply, gallery: (reply._meta as Record<string, Gallery>)["blenderBridge/gallery"]!,
        info: (reply.structuredContent as {gallery: {name: string; entry_id: string; position: number; count: number; replaced: boolean}}).gallery};
    };
    const first = await call(1, {slot: "before", label: "Before"});
    expect(first.info).toEqual({name: "recent", entry_id: first.gallery.current, position: 1, count: 1, replaced: false});
    expect(first.gallery.entries).toEqual([expect.objectContaining({id: first.gallery.current, slot: "before", label: "Before"})]);
    expect(first.gallery.entries[0]!.base64).toBeUndefined();
    const second = await call(2);
    expect(second.info).toMatchObject({position: 2, count: 2, replaced: false});
    expect(second.gallery.entries.map(e => e.id)).toEqual([first.gallery.current, second.gallery.current]);
    expect(second.gallery.entries[0]!.base64).toBe(jpeg.toString("base64"));
    expect(second.gallery.entries[1]!.base64).toBeUndefined();
    const replaced = await call(3, {slot: "before", label: "Before v2"});
    expect(replaced.info).toMatchObject({position: 1, count: 2, replaced: true});
    expect(replaced.gallery.entries.map(e => e.id)).toEqual([replaced.gallery.current, second.gallery.current]);
    expect(replaced.gallery.entries[0]!.label).toBe("Before v2");
    const other = await call(4, {gallery: "cameras"});
    expect(other.info).toMatchObject({name: "cameras", position: 1, count: 1});
    expect(JSON.stringify(other.reply.structuredContent)).not.toContain(jpeg.toString("base64"));
    expect(other.reply.content).toHaveLength(1);
    for (const [id, args] of [[5, {gallery: "Bad Name"}], [6, {slot: ""}], [7, {label: "x".repeat(81)}]] as const) {
      child.call(id, "blender_show_preview", args);
      expect((await child.reply(id)).result!.isError).toBe(true);
    }
    mode = "error"; await new Promise((r) => setTimeout(r, 20));
    child.call(8, "blender_show_preview");
    expect((await child.reply(8)).result!.isError).toBe(true);
    mode = "ok"; await new Promise((r) => setTimeout(r, 20));
    const after = await call(9);
    expect(after.info).toMatchObject({name: "recent", position: 3, count: 3});
  });

  it("Q2/Q3 success and invalid input: no bridge text leaks", async () => {
    const { child } = await start();
    child.call(1, "blender_show_preview");
    const reply = (await child.reply(1)).result!;
    expect(reply.isError).not.toBe(true);
    expect(reply.content).toHaveLength(1);
    assertNoPreviewLeak(reply, child.stderrText(), marker);
    expect(JSON.stringify(reply.structuredContent)).not.toContain(jpeg.toString("base64"));
    const meta = reply._meta as Record<string, { base64: string; sha256: string }>;
    expect(meta["blenderBridge/image"]?.base64).toBe(jpeg.toString("base64"));
    expect(meta["blenderBridge/image"]?.sha256).toBe(createHash("sha256").update(jpeg).digest("hex"));
    expect(child.stderrText()).not.toContain(marker);
    child.call(2, "blender_show_preview", { width: 1 });
    const invalid = (await child.reply(2)).result!;
    expect(invalid.isError).toBe(true);
    expect(invalid.structuredContent).toBeUndefined();
    const invalidContent = invalid.content as { type: unknown; text: unknown }[];
    expect(invalidContent).toHaveLength(1);
    expect(invalidContent[0]?.type).toBe("text");
    expect(invalidContent[0]?.text).toMatch(/^MCP error -32602/);
    child.call(12, "blender_show_preview", { format: "png" });
    const pngRefusal = (await child.reply(12)).result!;
    expect(pngRefusal.isError).toBe(true);
    expect(JSON.stringify(pngRefusal)).toContain("Use JPEG for the preview UI or use blender_render_preview for PNG.");
    expect(requests).toEqual(["render_preview"]);
    mode = "error"; await new Promise((r) => setTimeout(r, 20));
    child.call(3, "blender_show_preview");
    const failure = (await child.reply(3)).result!;
    expect(failure.isError).toBe(true);
    expect(failure._meta).toBeUndefined();
    assertNoPreviewLeak(failure, child.stderrText(), marker);
    expect(failure.structuredContent?.error).toEqual({ code: "RENDER_FAILED", message: "Blender preview rendering failed." });
  });
  it("explains a modeling preview refused for active modifiers", async () => {
    const { child } = await start();
    mode = "modeling-rejected";
    child.call(1, "blender_show_preview", { width: 768, height: 768, view: "iso", view_mode: "solid", format: "jpeg" });
    const failure = (await child.reply(1)).result!;
    expect(failure.structuredContent?.error).toMatchObject({ code: "VALIDATION_ERROR" });
    expect(JSON.stringify(failure.content)).toContain("Select compatible meshes with focus_names");
    expect(failure._meta).toBeUndefined();
    assertNoPreviewLeak(failure, child.stderrText(), marker);
  });
  it("Q2 timeout and cancellation retain existing semantics without retry", async () => {
    const { child } = await start(); mode = "hang"; await new Promise((r) => setTimeout(r, 20));
    child.call(1, "blender_show_preview");
    expect((await child.reply(1)).result?.structuredContent?.error).toEqual({ code: "COMMAND_TIMEOUT", message: "Blender preview timed out." });
    child.call(2, "blender_show_preview");
    await until(() => requests.length === 2);
    child.send({ jsonrpc: "2.0", method: "notifications/cancelled", params: { requestId: 2 } });
    child.send({ jsonrpc: "2.0", id: 3, method: "tools/list", params: {} });
    await child.reply(3);
    child.endStdin(); await child.exited(2500);
    expect(child.peekReply(2)).toBeUndefined();
    expect(requests).toEqual(["render_preview", "render_preview"]);
    expect(child.logs()).toContainEqual(expect.objectContaining({ outcome: "cancelled" }));
  });
  it("Q4 formats, malformed data and near-limit response", async () => {
    const { child } = await start();
    let id = 0;
    for (const bytes of [jpeg, Buffer.concat([jpeg, Buffer.alloc(262144 - jpeg.length)])]) {
      const value = imageResult(bytes, "image/jpeg");
      result = value; await new Promise((r) => setTimeout(r, 20)); child.call(++id, "blender_show_preview");
      const reply = (await child.reply(id)).result!;
      expect(reply.isError).not.toBe(true);
      expect((reply._meta as Record<string, { base64: string }>)["blenderBridge/image"]?.base64).toBe(value.image_base64);
    }
    const good = imageResult(jpeg, "image/jpeg");
    result = { ...good, evaluation_mode: "base_mesh" };
    child.call(++id, "blender_show_preview");
    expect(JSON.stringify((await child.reply(id)).result?.content)).toContain("Base meshes only");
    for (const value of [imageResult(png), { ...good, image_base64: "%%%=" },
      { ...good, byte_size: jpeg.length + 1 }, { ...imageResult(png), mime_type: "image/jpeg" },
      { ...good, image_base64: "QUJD" }, { ...good, width: 2049 },
      imageResult(Buffer.alloc(262145), "image/jpeg")]) {
      result = value; await new Promise((r) => setTimeout(r, 20)); child.call(++id, "blender_show_preview");
      const reply = (await child.reply(id)).result!;
      expect(reply.isError).toBe(true); expect(reply._meta).toBeUndefined();
    }
  });
  for (const setting of ["off", "on"] as const) {
    it(`Q9 native output unchanged at ${setting}`, async () => {
      const { child } = await start(setting);
      for (const bytes of [png, Buffer.concat([png, Buffer.alloc(70000)])]) {
        result = imageResult(bytes); await new Promise((r) => setTimeout(r, 20)); child.call(bytes.length, "blender_render_preview");
        const reply = (await child.reply(bytes.length)).result!;
        const stripped = Object.fromEntries(Object.entries(result).filter(([key]) => key !== "image_base64"));
        expect(reply.content).toEqual([{ type: "text", text: "Preview render completed." }, { type: "image", data: bytes.toString("base64"), mimeType: "image/png" }]);
        expect(reply.structuredContent?.result).toEqual(bytes.toString("base64").length <= 65536 ? result : stripped);
        expect(reply.structuredContent?.warnings).toEqual([marker]);
      }
    });
  }
});
