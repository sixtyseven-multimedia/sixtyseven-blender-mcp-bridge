// Requirements that are not visible in tools/list:
// G1 fail closed before the server listens, G2 public Zod interfaces only, G3 reference data is never written.
import { readdirSync, readFileSync } from "node:fs";
import net from "node:net";
import { join, relative } from "node:path";
import { z } from "zod";
import { startHttpServer } from "../../src/transport.js";
import type { ToolDefinition } from "../../src/tools/common.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import { ROOT } from "./data.js";
import type { Violation } from "./engine.js";
import { mockClient, mockConfig, silentLogger, startMockBridge } from "./harness.js";

const tagged = (a: z.ZodRawShape, b: z.ZodRawShape) =>
  z.discriminatedUnion("kind", [
    z.object({ kind: z.literal("a"), ...a }).strict(),
    z.object({ kind: z.literal("b"), ...b }).strict()
  ]);

/** Constructs that cannot be projected safely. The server must refuse to start with a clear error. */
export const UNSUPPORTED: Record<string, () => z.ZodType> = {
  "plain-union": () => z.union([z.object({ a: z.string() }).strict(), z.object({ b: z.string() }).strict()]),
  "intersection": () => z.intersection(z.object({ a: z.string() }), z.object({ b: z.string() })),
  "root-transform": () => z.object({ a: z.string() }).strict().transform((v) => v),
  "root-string": () => z.string(),
  "root-record": () => z.record(z.string(), z.string()),
  "root-lazy": () => z.lazy(() => z.string()),
  "unlisted-empty-object": () => z.object({}).strict(),
  "conflicting-field-types": () => tagged({ x: z.string() }, { x: z.number() }),
  "conflicting-field-bounds": () => tagged({ x: z.number().max(1) }, { x: z.number().max(2) }),
  "transform-inside-variant": () => tagged({ x: z.string().transform((v) => v.length) }, {}),
  "plain-union-inside-variant": () => tagged({ x: z.union([z.string(), z.number()]) }, {}),
  "non-object-nested-union": () => tagged({ x: z.discriminatedUnion("m", [z.object({ m: z.literal("p"), y: z.string() }), z.object({ m: z.literal("q"), y: z.number() })]) }, {})
};

/** Must keep starting, otherwise the guard would merely reject everything. */
export const SUPPORTED: Record<string, () => z.ZodType> = {
  "strict-object": () => z.object({ a: z.string() }).strict(),
  "refined-object": () => z.object({ a: z.string().optional() }).strict().refine(() => true),
  "discriminated-union": () => tagged({ x: z.string() }, { y: z.number().default(1) })
};

export const probeName = "blender_zz_contract_probe";

/** Schemas of the current run that a correct server must refuse. Lets test stand-ins act as an oracle. */
export const unsupportedProbes = new WeakSet<object>();

export type StartServer = typeof startHttpServer;

interface Attempt {
  started: boolean;
  message: string;
  /** Calls to listen() made while startHttpServer ran, successful or not. */
  listenCalls: number;
}

/**
 * Counts every listen() on any net/http/tls server of this process while `action` runs.
 * http.Server and tls.Server inherit listen() from net.Server.
 */
const countingListen = async <T>(action: () => Promise<T>, seen: { calls: number }): Promise<T> => {
  const prototype = net.Server.prototype as unknown as { listen: (this: net.Server, ...parameters: unknown[]) => net.Server };
  const original = prototype.listen;
  prototype.listen = function (this: net.Server, ...parameters: unknown[]) {
    seen.calls += 1;
    return original.apply(this, parameters);
  };
  try {
    return await action();
  } finally {
    prototype.listen = original;
  }
};

const tryStart = async (schema: z.ZodType | undefined, start: StartServer): Promise<Attempt> => {
  // The mock bridge listens BEFORE the counter is installed, so it is never counted.
  const bridge = await startMockBridge();
  const injected: ToolDefinition | undefined = schema && {
    ...TOOL_DEFINITIONS[0]!,
    name: probeName,
    inputSchema: schema
  };
  const length = TOOL_DEFINITIONS.length;
  if (injected) TOOL_DEFINITIONS.push(injected);
  const seen = { calls: 0 };
  try {
    const running = await countingListen(() => start({ ...mockConfig(bridge), mcpPort: 0 }, mockClient(bridge), silentLogger()), seen);
    await running.close();
    return { started: true, message: "", listenCalls: seen.calls };
  } catch (error) {
    return { started: false, message: error instanceof Error ? error.message : String(error), listenCalls: seen.calls };
  } finally {
    TOOL_DEFINITIONS.length = length;
    await bridge.close();
  }
};

/** `start` is replaceable only so that tests can prove which implementations this check rejects. */
export const checkFailClosed = async (start: StartServer = startHttpServer): Promise<Violation[]> => {
  const out: Violation[] = [];
  const add = (subject: string) => out.push({ rule: "G1", tool: "*", subject });
  const expectStart = async (label: string, schema: z.ZodType | undefined) => {
    const result = await tryStart(schema, start);
    if (!result.started) add(`${label} refused`);
    // Positive control of the instrumentation: a started server must have been seen listening exactly once.
    else if (result.listenCalls !== 1) add(`${label}: listen() observed ${result.listenCalls} times on a successful start`);
  };
  await expectStart("unmodified catalogue", undefined);
  for (const [label, build] of Object.entries(SUPPORTED)) await expectStart(`supported construct ${label}`, build());
  for (const [label, build] of Object.entries(UNSUPPORTED)) {
    const schema = build();
    unsupportedProbes.add(schema);
    const result = await tryStart(schema, start);
    if (result.started) add(`server started with ${label}`);
    else {
      // The refusal must happen before the port is ever opened, not after opening and closing it again.
      if (result.listenCalls !== 0) add(`listen() was called before the refusal: ${label}`);
      if (!result.message.includes(probeName)) add(`error does not name the tool: ${label}`);
    }
  }
  return out;
};

const files = (dir: string, match: RegExp): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? files(join(dir, e.name), match) : match.test(e.name) ? [join(dir, e.name)] : []
  );

export const zodInternalUses = (source: string): boolean => /(\.|\[["'])_(zod|def)\b/.test(source);

export const checkPublicZodOnly = (): Violation[] =>
  files(join(ROOT, "src"), /\.ts$/)
    .filter((path) => zodInternalUses(readFileSync(path, "utf8")))
    .map((path) => ({ rule: "G2", tool: "*", subject: `Zod internals in ${relative(ROOT, path)}` }));

// Assembled from parts so that this list does not match itself.
export const WRITE_APIS = new RegExp(
  ["write" + "File", "append" + "File", "createWrite" + "Stream", "toMatch(File|Inline)?" + "Snapshot", "write_" + "text", "write_" + "bytes", "open\\([^)]*['\"][wax]"].join("|")
);

export const checkReferencesNeverWritten = (): Violation[] => {
  const out: Violation[] = [];
  const add = (subject: string) => out.push({ rule: "G3", tool: "*", subject });
  // mutate.ts is the single exception: it writes into a throwaway copy only (see its guard).
  const scanned = [
    ...files(join(ROOT, "tests", "contract"), /\.(ts|mjs)$/).filter((p) => !p.endsWith("mutate.ts")),
    join(ROOT, "tests", "python", "test_contract_vectors.py")
  ];
  for (const path of scanned) if (WRITE_APIS.test(readFileSync(path, "utf8"))) add(`write API in ${relative(ROOT, path)}`);
  const automation = [join(ROOT, "package.json"), ...files(join(ROOT, ".github"), /\.ya?ml$/)];
  for (const path of automation) {
    for (const line of readFileSync(path, "utf8").split("\n"))
      if (/contract/i.test(line) && /(--update|\s-u\b|update|regenerate|accept)/i.test(line)) add(`update command in ${relative(ROOT, path)}`);
  }
  return out;
};
