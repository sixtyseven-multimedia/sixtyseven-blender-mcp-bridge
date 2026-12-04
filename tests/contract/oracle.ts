// Verdict for source mutations (S4). A mutation is killed only by exactly the expected change in violations.
export const REPORT_PREFIX = "CONTRACT-REPORT:";
export const EXPECTED_EXIT = 1;

export interface RunResult {
  exitCode: number | null;
  output: string;
}
export interface Report {
  complete: true;
  vectors: number;
  /** Full violation lines: "RULE tool | subject", with vector ids, schema pointers and values. */
  violations: string[];
}

export const readReport = (output: string): Report | undefined => {
  const lines = output.split(/\r?\n/).filter((l) => l.startsWith(REPORT_PREFIX));
  if (lines.length !== 1) return undefined;
  try {
    const report = JSON.parse(lines[0]!.slice(REPORT_PREFIX.length)) as Report;
    return report.complete === true && report.vectors > 0 && Array.isArray(report.violations) ? report : undefined;
  } catch {
    return undefined;
  }
};

export interface Expectation {
  /** Full violation lines that must newly appear compared with the reference run. "RULE tool" alone never matches. */
  appears: string[];
  /** Full violation lines that must disappear. */
  disappears?: string[];
}

/** Multiset difference: a line that occurs more often than before counts as often as it was added. */
const added = (from: string[], to: string[]): string[] => {
  const remaining = [...from];
  return to.filter((line) => {
    const at = remaining.indexOf(line);
    if (at === -1) return true;
    remaining.splice(at, 1);
    return false;
  });
};

/** Returns null for exactly the expected kill, otherwise the reason why the run does not count. */
export const judge = (run: RunResult, reference: Report, expected: Expectation): string | null => {
  if (run.exitCode !== EXPECTED_EXIT) return `exit code ${run.exitCode}, expected ${EXPECTED_EXIT}`;
  const report = readReport(run.output);
  if (!report) return "no complete report: crash, import error or aborted run";
  if (report.vectors !== reference.vectors) return `executed ${report.vectors} vectors, reference ${reference.vectors}`;
  if (!expected.appears.length && !expected.disappears?.length) return "empty expectation";
  const appeared = added(reference.violations, report.violations).sort();
  const vanished = added(report.violations, reference.violations).sort();
  const same = (x: string[], y: string[]) => JSON.stringify(x) === JSON.stringify([...y].sort());
  if (!same(appeared, expected.appears)) return `appeared ${JSON.stringify(appeared)}, expected ${JSON.stringify(expected.appears)}`;
  if (!same(vanished, expected.disappears ?? [])) return `vanished ${JSON.stringify(vanished)}, expected ${JSON.stringify(expected.disappears ?? [])}`;
  return null;
};
