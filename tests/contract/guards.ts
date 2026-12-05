// Requirements that are not visible in tools/list:
// G1 fail closed before the transport is connected, G2 public Zod interfaces only, G3 reference data is never written.
import { readdirSync, readFileSync } from "node:fs";
import net from "node:net";
import { join, relative } from "node:path";
import { PassThrough, Writable } from "node:stream";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { Protocol } from "@modelcontextprotocol/sdk/shared/protocol.js";
import { z } from "zod";
import { vi } from "vitest";
import { startStdioServer } from "../../src/stdio-server.js";
import type { ToolDefinition } from "../../src/tools/common.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";
import { projectedInputs } from "../../src/tools/input-publication.js";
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

export type StartServer = typeof startStdioServer;

/** What happened while the start function ran. */
interface Observed {
  /** Calls to connect() on any SDK protocol object, and to start() on any STDIO server transport. */
  connectCalls: number;
  startCalls: number;
  /** Calls to listen() on any server, successful or not. */
  listenCalls: number;
  /** Consumers added to, and bytes written to, the injected streams. */
  injectedConsumers: number;
  injectedBytes: number;
  /** Listeners added to, and writes on, the streams of this process. */
  processListeners: number;
  processWrites: number;
}

interface Attempt extends Observed {
  started: boolean;
  message: string;
}

type Method = (this: unknown, ...parameters: unknown[]) => unknown;

/** Replaces a prototype method with a counting one and returns the function that restores it. */
const countCalls = (owner: object, name: string, count: () => void): (() => void) => {
  const methods = owner as Record<string, Method>;
  const original = methods[name]!;
  methods[name] = function (this: unknown, ...parameters: unknown[]) {
    count();
    return original.apply(this, parameters);
  };
  return () => {
    methods[name] = original;
  };
};

/**
 * Starts with injected streams and observes the whole process while `start` runs. The counters sit on the
 * prototypes (net.Server covers http and tls), so they do not depend on which objects the server creates.
 */
const observeStart = async (start: StartServer, bridge: Parameters<typeof mockConfig>[0], seen: Observed) => {
  const injectedInput = new PassThrough();
  const injectedOutput = new Writable({
    write(chunk: Buffer, _encoding, callback) {
      seen.injectedBytes += chunk.length;
      callback();
    }
  });
  injectedInput.on("newListener", (event: string | symbol) => {
    if (event === "data" || event === "readable") seen.injectedConsumers += 1;
  });

  const input = process.stdin;
  const output = process.stdout;
  const added = (event: string | symbol) => {
    if (event !== "newListener" && event !== "removeListener") seen.processListeners += 1;
  };
  input.on("newListener", added);
  output.on("newListener", added);

  const restore = [
    countCalls(output, "write", () => (seen.processWrites += 1)),
    countCalls(Protocol.prototype, "connect", () => (seen.connectCalls += 1)),
    countCalls(StdioServerTransport.prototype, "start", () => (seen.startCalls += 1)),
    countCalls(net.Server.prototype, "listen", () => (seen.listenCalls += 1))
  ];
  try {
    const running = await start(mockConfig(bridge), mockClient(bridge), silentLogger(), {
      stdin: injectedInput,
      stdout: injectedOutput,
      exit: () => {}
    });
    return { running, snapshot: { ...seen } };
  } catch (error) {
    throw Object.assign(new Error(error instanceof Error ? error.message : String(error)), { snapshot: { ...seen } });
  } finally {
    for (const undo of restore) undo();
    input.off("newListener", added);
    output.off("newListener", added);
  }
};

const nothingObserved = (): Observed => ({
  connectCalls: 0, startCalls: 0, listenCalls: 0, injectedConsumers: 0, injectedBytes: 0, processListeners: 0, processWrites: 0
});

const tryStart = async (schema: z.ZodType | undefined, start: StartServer): Promise<Attempt> => {
  // The mock bridge listens BEFORE the counters are installed, so it is never counted.
  const bridge = await startMockBridge();
  const injected: ToolDefinition | undefined = schema && {
    ...TOOL_DEFINITIONS[0]!,
    name: probeName,
    inputSchema: schema
  };
  const length = TOOL_DEFINITIONS.length;
  if (injected) TOOL_DEFINITIONS.push(injected);
  // The G1 fixture for a discriminated union is explicitly registered, just like a real tool.
  const originalGet = projectedInputs.get.bind(projectedInputs);
  const registry = schema instanceof z.ZodDiscriminatedUnion
    ? vi.spyOn(projectedInputs, "get").mockImplementation((name) => name === probeName ? TOOL_DEFINITIONS.find((tool) => tool.name === name)?.inputSchema : originalGet(name))
    : undefined;
  try {
    const { running, snapshot } = await observeStart(start, bridge, nothingObserved());
    await running.close("stdin_end");
    return { started: true, message: "", ...snapshot };
  } catch (error) {
    const { message, snapshot } = error as Error & { snapshot?: Observed };
    return { started: false, message, ...(snapshot ?? nothingObserved()) };
  } finally {
    registry?.mockRestore();
    TOOL_DEFINITIONS.length = length;
    await bridge.close();
  }
};

/** `start` is replaceable only so that tests can prove which implementations this check rejects. */
export const checkFailClosed = async (start: StartServer = startStdioServer): Promise<Violation[]> => {
  const out: Violation[] = [];
  const add = (subject: string) => out.push({ rule: "G1", tool: "*", subject });
  const expectStart = async (label: string, schema: z.ZodType | undefined) => {
    const result = await tryStart(schema, start);
    if (!result.started) {
      add(`${label} refused`);
      return;
    }
    // Positive control of the instrumentation: a started server must have been seen connecting exactly once.
    if (result.connectCalls !== 1 || result.startCalls !== 1)
      add(`${label}: connect observed ${result.connectCalls} times and transport start ${result.startCalls} times on a successful start`);
    if (result.listenCalls !== 0) add(`${label}: listen() observed ${result.listenCalls} times on a successful start`);
    if (result.processListeners !== 0 || result.processWrites !== 0) add(`${label}: process stdio was used on a successful start`);
  };
  await expectStart("unmodified catalogue", undefined);
  for (const [label, build] of Object.entries(SUPPORTED)) await expectStart(`supported construct ${label}`, build());
  for (const [label, build] of Object.entries(UNSUPPORTED)) {
    const schema = build();
    unsupportedProbes.add(schema);
    const result = await tryStart(schema, start);
    if (result.started) add(`server started with ${label}`);
    else {
      // The refusal must happen before the transport is ever connected, not after connecting and closing it again.
      if (result.connectCalls !== 0 || result.startCalls !== 0) add(`transport was connected before the refusal: ${label}`);
      if (result.injectedConsumers !== 0 || result.injectedBytes !== 0) add(`injected streams were used before the refusal: ${label}`);
      if (result.processListeners !== 0 || result.processWrites !== 0) add(`process stdio was used before the refusal: ${label}`);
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
    .map((path) => ({ rule: "G2", tool: "*", subject: `Zod internals in ${relative(ROOT, path).split("\\").join("/")}` }));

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
