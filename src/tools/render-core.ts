import { BridgeError } from "../errors.js";
import type { BlenderBridgeClient, BridgeCommandResult } from "../bridge/client.js";

/** Transport-neutral render outcome; each presentation owns its public response. */
export type RenderOutcome = { ok: true; bridge: BridgeCommandResult } | { ok: false; error: BridgeError };

export const renderPreview = async (
  client: BlenderBridgeClient,
  args: unknown,
  timeoutMs: number,
  signal?: AbortSignal
): Promise<RenderOutcome> => {
  try {
    return { ok: true, bridge: await client.call("render_preview", args, {
      readOnly: true, timeoutMs, ...(signal ? { signal } : {})
    }) };
  } catch (error) {
    return { ok: false, error: error instanceof BridgeError ? error :
      new BridgeError({ code: "INTERNAL_ERROR", message: "Unexpected MCP tool failure." }) };
  }
};
