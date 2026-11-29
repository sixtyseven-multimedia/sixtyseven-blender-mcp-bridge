// Prüfung der vorgesehenen Wegwerfszene (Vertragsergänzung 1, WS1 bis WS6). Schutz gegen Verwechslung,
// nicht gegen Absicht. Nutzt nur die beiden vorhandenen Lesewerkzeuge.

export const SCRIPT_OBJECT_PATTERN = /^(CodexLiveCube|CodexLiveKeyLight|CodexLiveCamera)(\.\d{3,})?$/;
const BLEND_PATTERN = /(^|\/)wegwerf-([A-Z0-9]{8,})\.blend$/;
const MAX_OBJECTS = 500;

export type ReadTool = (name: "blender_get_status" | "blender_get_scene_summary", args: Record<string, unknown>) => Promise<unknown>;

export interface ThrowawayExpectation {
  blendPath: string;
  marker: string;
}

export class SceneRefused extends Error {
  constructor(readonly condition: string) {
    // Meldungen nennen die verletzte Bedingung, nicht den Szeneninhalt.
    super(`Not the intended throwaway scene (condition ${condition}). Nothing was changed.`);
    this.name = "SceneRefused";
  }
}

/** WS1: Schalter UND erwarteter Pfad; kein Vorgabewert. */
export const expectationFrom = (env: NodeJS.ProcessEnv): ThrowawayExpectation => {
  const blendPath = env.BLENDER_THROWAWAY_BLEND ?? "";
  const match = BLEND_PATTERN.exec(blendPath);
  if (env.BLENDER_THROWAWAY_CONFIRM !== "1" || !match) {
    throw new SceneRefused("WS1");
  }
  return { blendPath, marker: `BRIDGE_WEGWERF_${match[2]}` };
};

const record = (value: unknown): Record<string, unknown> | undefined =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : undefined;

const resultOf = (reply: unknown): Record<string, unknown> | undefined => {
  const structured = record(record(reply)?.structuredContent);
  return structured?.ok === true ? record(structured.result) : undefined;
};

/** Prüft WS2 bis WS6 und liefert die Namen der vorhandenen Skriptobjekte. WS3 nur beim Eintritt. */
export const verifyThrowawayScene = async (
  read: ReadTool,
  expected: ThrowawayExpectation,
  atEntry: boolean
): Promise<string[]> => {
  const status = resultOf(await read("blender_get_status", {}));
  if (!status || status.project_root_configured !== true || status.blend_filepath !== expected.blendPath) {
    throw new SceneRefused("WS2");
  }
  if (atEntry && status.has_unsaved_changes !== false) {
    throw new SceneRefused("WS3");
  }
  const summary = resultOf(await read("blender_get_scene_summary", { include_hidden: true, max_objects: MAX_OBJECTS }));
  const objects = summary?.objects;
  if (!summary || !Array.isArray(objects) || summary.truncated !== false) {
    throw new SceneRefused("WS4");
  }
  const names = objects.map((entry) => record(entry)?.name);
  if (!names.every((name): name is string => typeof name === "string") || !names.includes(expected.marker)) {
    throw new SceneRefused("WS4");
  }
  const others = names.filter((name) => name !== expected.marker);
  if (!others.every((name) => SCRIPT_OBJECT_PATTERN.test(name))) {
    throw new SceneRefused("WS5");
  }
  if (typeof status.object_count !== "number" || status.object_count !== summary.matching_objects || summary.matching_objects !== names.length) {
    throw new SceneRefused("WS6");
  }
  return others;
};
