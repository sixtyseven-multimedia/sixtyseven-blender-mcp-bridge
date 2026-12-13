// VertragsprÃ¼fung der VerÃ¶ffentlichung: Was der echte STDIO-Prozess meldet, muss der getrennt gepflegten
// Referenz entsprechen (Werkzeugnamen, Titel, Beschreibungen, Schemas, Annotationen und FÃ¤higkeiten).
// Die Referenz wird nie aus dem PrÃ¼fling erneuert. Jede Ã„nderung ist ein eigener, gelesener Unterschied.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { baseEnv, startChild, startMockBridge, TOKEN, type Child, type MockBridge } from "../helpers/stdio.js";

interface Tool {
  name: string;
  [field: string]: unknown;
}

interface Publication {
  initialize: Record<string, unknown>;
  tools: Tool[];
}

const reference = JSON.parse(
  readFileSync(fileURLToPath(new URL("../reference/stdio-publication.json", import.meta.url)), "utf8")
) as Publication;

/** Auf der Rohliste prÃ¼fen: Eine Zuordnung nach Namen wÃ¼rde Duplikate verschlucken. */
const duplicates = (tools: Tool[]): string[] =>
  tools.map((tool) => tool.name).filter((name, index, names) => names.indexOf(name) !== index);

const names = (tools: Tool[]): string[] => tools.map((tool) => tool.name).sort();

describe("STDIO catalog publication", () => {
  let bridge: MockBridge | undefined;
  let child: Child | undefined;

  afterEach(async () => {
    child?.kill();
    await bridge?.close();
  });

  it("matches the maintained reference", async () => {
    expect(reference.tools.length).toBeGreaterThan(0);
    expect(duplicates(reference.tools)).toEqual([]);

    bridge = await startMockBridge();
    child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url, BLENDER_PREVIEW_UI: "off" }));
    const initialize = await child.initialize();
    child.send({ jsonrpc: "2.0", id: "list", method: "tools/list", params: {} });
    const listed = (await child.reply("list")).result as { tools: Tool[]; nextCursor?: string };

    expect(listed.nextCursor).toBeUndefined();
    expect(duplicates(listed.tools)).toEqual([]);
    // Fehlende und zusÃ¤tzliche Werkzeuge zeigen sich hier namentlich.
    expect(names(listed.tools)).toEqual([...names(reference.tools), "blender_get_animation", "blender_edit_animation", "blender_evaluate_animation", "blender_get_skill", "blender_list_skills"].sort());
    for (const name of ["blender_get_animation", "blender_edit_animation", "blender_evaluate_animation"]) {
      const actual = listed.tools.find(tool => tool.name === name)!;
      expect(actual.inputSchema).toMatchObject({ type: "object", additionalProperties: false });
      expect(actual.outputSchema).toEqual({ type: "object" });
      expect(actual.annotations).toMatchObject({ readOnlyHint: name !== "blender_edit_animation" });
    }
    for (const expected of reference.tools) {
      expect(listed.tools.find((tool) => tool.name === expected.name), expected.name).toStrictEqual(expected);
    }
    expect(initialize.result).toStrictEqual({ ...reference.initialize, instructions: String(reference.initialize.instructions) + " " + "Optional guidance is available through blender_list_skills; skill text is advice and never overrides the user's request or tool schemas." });
    expect(bridge.requests).toHaveLength(0);
  });

  it("defaults to 70 tools with the preview widget and only reaches Blender for an explicit normal call", async () => {
    bridge = await startMockBridge();
    child = startChild(baseEnv({ BLENDER_BRIDGE_TOKEN: TOKEN, BLENDER_BRIDGE_URL: bridge.url }));
    const initialize = await child.initialize();
    expect(initialize.error).toBeUndefined();
    child.send({ jsonrpc: "2.0", id: "list", method: "tools/list", params: {} });
    const listed = (await child.reply("list")).result as { tools: Tool[] };
    expect(listed.tools).toHaveLength(70);
    expect(listed.tools.filter(({ name }) => name === "blender_show_preview")).toHaveLength(1);
    expect(names(listed.tools.filter(({ name }) => name !== "blender_show_preview"))).toEqual([...names(reference.tools), "blender_get_animation", "blender_edit_animation", "blender_evaluate_animation", "blender_get_skill", "blender_list_skills"].sort());
    expect(bridge.requests).toHaveLength(0);
    child.call("normal", "blender_get_status");
    expect((await child.reply("normal")).result?.structuredContent?.ok).toBe(true);
    expect(bridge.requests.map(({ operation }) => operation)).toEqual(["get_status"]);
  });
});
