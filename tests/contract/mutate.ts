// Source mutation runner. Mutates a THROWAWAY COPY only and judges each run with oracle.ts.
//   node node_modules/tsx/dist/cli.mjs tests/contract/mutate.ts
// Exit 0 only if every mutation is killed by exactly its expected change and no control counts.
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve, sep } from "node:path";
import { ROOT, hashReferenceFiles } from "./data.js";
import { judge, readReport, type Expectation, type RunResult } from "./oracle.js";
import { s2Mutations } from "./s2-mutations.js";

interface Mutation {
  id: string;
  file: string;
  find: string;
  replace: string;
  expected: Expectation;
}

// Applicable to the unchanged baseline sources. Expectations were written before the first run.
// The mutations that need the projection (S2) are specified in contract/MUTATION-PROCEDURE.md.
const MUTATIONS: Mutation[] = [
  {
    id: "SM-B1 object no longer strict",
    file: "src/bridge/schemas.ts",
    find: "    current_name: objectNameSchema,\n    new_name: nameSchema\n  })\n  .strict();",
    replace: "    current_name: objectNameSchema,\n    new_name: nameSchema\n  });",
    expected: {
      appears: [
        "C11 rename_object | publication differs from golden at /inputSchema/additionalProperties: golden=false observed=<absent>",
        "C11 rename_object | runtime schema differs from golden at /additionalProperties: golden=false observed=<absent>",
        "C2 rename_object | open object at '': additionalProperties=<absent>",
        "C7 rename_object | reached bridge: rename_object/unknown/_"
      ]
    }
  },
  {
    id: "SM-B2 bound tightened",
    file: "src/bridge/schemas.ts",
    find: "samples: z.number().int().min(1).max(64).default(16),",
    replace: "samples: z.number().int().min(1).max(63).default(16),",
    expected: {
      appears: [
        "C11 render_preview | publication differs from golden at /inputSchema/properties/samples/maximum: golden=64 observed=63",
        "C11 render_preview | runtime schema differs from golden at /properties/samples/maximum: golden=64 observed=63",
        "C5 render_preview | refused by publication: render_preview/limit/render_preview.samples.maximum/at: data/samples must be <= 63",
        "C6 render_preview | render_preview/limit/render_preview.samples.maximum/at: requests=0 operation=none"
      ]
    }
  },
  {
    id: "SM-B3 runtime-only rule removed",
    file: "src/bridge/schemas.ts",
    find: "    if (!value.color && value.strength === undefined) {",
    replace: "    if (value.color === null) {",
    expected: {
      appears: [
        "C7 set_world | reached bridge: set_world/rule/R-WORLD-AT-LEAST-ONE",
        "C8 set_world | stale register entry: set_world/rule/R-WORLD-AT-LEAST-ONE"
      ]
    }
  },
  {
    id: "SM-B4 default changed",
    file: "src/bridge/schemas.ts",
    find: "    set_active: z.boolean().default(true),",
    replace: "    set_active: z.boolean().default(false),",
    expected: {
      appears: [
        "C11 create_or_update_camera | publication differs from golden at /inputSchema/properties/set_active/default: golden=true observed=false",
        "C11 create_or_update_camera | runtime schema differs from golden at /properties/set_active/default: golden=true observed=false",
        "C15 create_or_update_camera | wire arguments: create_or_update_camera/positive/min: set_active expected=true observed=false"
      ]
    }
  },
  ...s2Mutations()
];

// Controls. None of these may be counted as a kill of ANY mutation above.
const CONTROLS: { id: string; file: string; find: string; replace: string }[] = [
  { id: "NC-1 no-op change", file: "src/tools/register-tools.ts", find: "export const TOOL_DEFINITIONS", replace: "// no-op\nexport const TOOL_DEFINITIONS" },
  { id: "NC-2 process exits 1 without a report", file: "src/tools/register-tools.ts", find: "export const TOOL_DEFINITIONS", replace: "process.exit(1);\nexport const TOOL_DEFINITIONS" },
  { id: "NC-3 import fails", file: "src/tools/register-tools.ts", find: "export const TOOL_DEFINITIONS", replace: "throw new Error(\"boom\");\nexport const TOOL_DEFINITIONS" },
  { id: "NC-4 process aborts", file: "src/tools/register-tools.ts", find: "export const TOOL_DEFINITIONS", replace: "process.abort();\nexport const TOOL_DEFINITIONS" },
  { id: "NC-5 unrelated real defect", file: "src/bridge/schemas.ts", find: "    linked_data: z.boolean().default(false),", replace: "    linked_data: z.boolean().default(true)," },
  // S1-R2: different defects that hit the SAME rules and tools as one of the mutations.
  { id: "NC-6 like SM-B2: other bound of the same tool", file: "src/bridge/schemas.ts", find: "    quality: z.number().int().min(30).max(95).default(85),", replace: "    quality: z.number().int().min(30).max(94).default(85)," },
  {
    id: "NC-7 like SM-B4: other default, same tool and same wire vector",
    file: "src/bridge/schemas.ts",
    find: "    create_if_missing: z.boolean().default(true),\n    set_active: z.boolean().default(true),",
    replace: "    create_if_missing: z.boolean().default(false),\n    set_active: z.boolean().default(true),"
  },
  {
    id: "NC-8 like SM-B1: opened differently, same rules, same leaked vector",
    file: "src/bridge/schemas.ts",
    find: "    current_name: objectNameSchema,\n    new_name: nameSchema\n  })\n  .strict();",
    replace: "    current_name: objectNameSchema,\n    new_name: nameSchema\n  })\n  .passthrough();"
  },
  {
    id: "NC-9 SM-B2 plus a second defect in the same tool",
    file: "src/bridge/schemas.ts",
    find: "samples: z.number().int().min(1).max(64).default(16),\n    format: z.enum(NATIVE_PREVIEW.formats).default(\"jpeg\"),\n    quality: z.number().int().min(30).max(95).default(85),",
    replace: "samples: z.number().int().min(1).max(63).default(16),\n    format: z.enum(NATIVE_PREVIEW.formats).default(\"jpeg\"),\n    quality: z.number().int().min(30).max(94).default(85),"
  }
];

const before = JSON.stringify(hashReferenceFiles());
// Inside the repository so that node_modules resolves; removed afterwards.
const work = mkdtempSync(join(ROOT, ".contract-mutants-"));

const insideWork = (path: string): string => {
  const full = resolve(work, path);
  if (!full.startsWith(work + sep)) throw new Error(`Refusing to write outside the throwaway copy: ${full}`);
  return full;
};

const run = (): RunResult => {
  const result = spawnSync(process.execPath, [join(ROOT, "node_modules", "tsx", "dist", "cli.mjs"), join(work, "tests", "contract", "report.ts")], {
    cwd: work,
    encoding: "utf8",
    timeout: 300000,
    maxBuffer: 64 * 1024 * 1024
  });
  return { exitCode: result.status, output: `${result.stdout}\n${result.stderr}` };
};

const withMutation = (file: string, find: string, replacement: string): RunResult => {
  const target = insideWork(file);
  const original = readFileSync(target, "utf8");
  const normalised = original.replaceAll("\r\n", "\n");
  if (normalised.split(find).length !== 2) throw new Error(`Anchor missing or ambiguous in ${file}: ${find}`);
  writeFileSync(target, normalised.replace(find, () => replacement));
  try {
    return run();
  } finally {
    writeFileSync(target, original);
  }
};

let failures = 0;
try {
  for (const entry of ["src", "tests", "contract", ".github", "package.json", "tsconfig.json"])
    cpSync(join(ROOT, entry), insideWork(entry), { recursive: true });

  const referenceRun = run();
  const reference = readReport(referenceRun.output);
  if (!reference) throw new Error(`No reference report (exit ${referenceRun.exitCode}):\n${referenceRun.output}`);
  console.log(`reference: exit ${referenceRun.exitCode}, ${reference.vectors} vectors, ${reference.violations.length} violation lines`);

  for (const mutation of MUTATIONS) {
    const result = withMutation(mutation.file, mutation.find, mutation.replace);
    const reason = judge(result, reference, mutation.expected);
    if (reason) failures += 1;
    console.log(reason ? `NOT PROVEN ${mutation.id}: ${reason}` : `KILLED ${mutation.id}: exit ${result.exitCode}, appeared exactly:\n    ${mutation.expected.appears.join("\n    ")}`);
  }
  for (const control of CONTROLS) {
    const result = withMutation(control.file, control.find, control.replace);
    const verdicts = MUTATIONS.map((m) => judge(result, reference, m.expected));
    const counted = verdicts.some((v) => v === null);
    if (counted) failures += 1;
    // Show whether the old rule-and-tool granularity would have been fooled by this control.
    const keys = (all: string[]) => [...new Set(all.map((l) => l.split(" | ")[0]!))].sort().join(",");
    const report = readReport(result.output);
    const appeared = report ? report.violations.filter((l) => !reference.violations.includes(l)) : [];
    const lookAlike = MUTATIONS.filter((m) => appeared.length > 0 && keys(appeared) === keys(m.expected.appears)).map((m) => m.id.split(" ")[0]);
    console.log(`${counted ? "ORACLE ACCEPTED A CONTROL" : "NOT COUNTED"} ${control.id}: exit ${result.exitCode}${lookAlike.length ? ` [same rule+tool keys as ${lookAlike.join(",")}]` : ""}; ${(verdicts[0] ?? "").slice(0, 120)}`);
  }
  const restored = readReport(run().output);
  if (JSON.stringify(restored?.violations) !== JSON.stringify(reference.violations)) {
    failures += 1;
    console.log("restored copy differs from reference");
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}
if (JSON.stringify(hashReferenceFiles()) !== before) {
  failures += 1;
  console.log("reference files changed");
}
console.log(failures ? `FAIL: ${failures}` : `PASS: ${MUTATIONS.length} source mutations killed on exact evidence, ${CONTROLS.length} controls not counted`);
process.exitCode = failures ? 1 : 0;
