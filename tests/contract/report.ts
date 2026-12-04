// Runs the whole contract and prints one machine-readable report line.
// Exit 0: no violations. Exit 1: violations (listed). Any other exit or a missing report line is not a result.
import { hashReferenceFiles } from "./data.js";
import { evaluate, lines, summarise, type Violation } from "./engine.js";
import { collectFacts } from "./facts.js";
import { checkFailClosed, checkPublicZodOnly, checkReferencesNeverWritten } from "./guards.js";
import { REPORT_PREFIX } from "./oracle.js";

const main = async (): Promise<void> => {
  const before = JSON.stringify(hashReferenceFiles());
  const facts = await collectFacts();
  const violations: Violation[] = [
    ...evaluate(facts),
    ...(await checkFailClosed()),
    ...checkPublicZodOnly(),
    ...checkReferencesNeverWritten()
  ];
  if (JSON.stringify(hashReferenceFiles()) !== before) violations.push({ rule: "G3", tool: "*", subject: "reference files changed during run" });
  if (process.argv.includes("--details")) for (const v of violations) console.log(`${v.rule}\t${v.tool}\t${v.subject}`);
  console.log(REPORT_PREFIX + JSON.stringify({ complete: true, vectors: facts.vectors.length, violations: lines(violations), keys: summarise(violations) }));
  process.exitCode = violations.length ? 1 : 0;
};

main().catch((error: unknown) => {
  console.error(error);
  process.exitCode = 70;
});
