# Source mutation procedure (H7)

## Verdict

A mutation counts as killed only if **all** of this holds (`tests/contract/oracle.ts`):

1. the contract report process exits with **exactly 1**;
2. exactly one complete report line exists and it executed the **same number of vectors** as the reference run;
3. the newly appearing **violation lines** equal the expected lines **exactly**, as a multiset;
4. the disappearing lines equal the expected lines exactly (none unless stated).

A violation line is `RULE tool | subject`. The subject names the concrete defect: vector id, JSON pointer or
field path, and expected and observed values. **A match of rule and tool alone never counts.** A different
defect that hits the same rule and tool, even on the same vector, is not a kill (controls NC-6 to NC-9).
Limit of this identity: two different source defects with completely identical observable effects are
indistinguishable.

A crash, abort, import error, timeout, other exit code, missing or duplicated report, partial run,
additional or foreign violation is **not** a kill. Expectations are written **before** the first run.
If an observation differs, the expectation is changed only with a written reason; a control is never relaxed.

## How to run

    node node_modules/tsx/dist/cli.mjs tests/contract/mutate.ts

The runner mutates a throwaway copy (`.contract-mutants-*`, removed afterwards), refuses to write
outside it, compares every run with an unmutated reference run and verifies that `contract/` is unchanged.

## Executed in S1 (baseline sources)

SM-B1 to SM-B4 and the controls NC-1 to NC-9; see `tests/contract/mutate.ts`. NC-6 to NC-9 produce the same
rule-and-tool keys as a mutation and must still not count; the runner prints this for each of them.

## Required in S2

The reference run is the green implementation. The historical table below records coarse predictions.
The runner uses the exact lines frozen in `tests/contract/s2-expectations.json` and the source edits in
`tests/contract/s2-mutations.ts`. Review both before the first S2 mutation run.

The exact predictions were derived from the hand-authored publication, the reviewed Golden diff, the
frozen vectors and the original runtime schemas. For publication defects the predicted schema changes
were applied to those reference facts and evaluated by the contract engine without executing a source
mutant. Startup expectations enumerate the named G1 probes. There are nine SM-P13 cases, one per forbidden
keyword. The runner compares each unchanged control against every expectation.

The coarse table does not constrain the exact predictions. Publishing defaults does not change JSON Schema
acceptance (C5), because AJV treats them as annotations. The inserted defaults still alter SDK acceptance or
arguments (C6/C7/C15). Requiring variant fields can also cause stale gap entries (C8). Restoring the nested
union makes its variant-specific hint and gap checks fail (C8/C13). These effects are included in the exact lines.

First S2 run at `436f7d6`: 25 of 26 mutations matched exactly; all nine controls were rejected. SM-P9
emitted all 12 predicted lines plus `G1 * | server started with non-object-nested-union`.
Returning the nested union directly skips both the projection and its strict-variant check, so the G1
probe starts. Claude independently reviewed this explanation in Hippocampus #295 and approved adding
the exact line. The first run remains failed. The revised expectation must be verified by a new run.

| ID | Mutation of the projection or guard | Expected new keys |
|---|---|---|
| SM-P1 | projection publishes defaults (R1) | C5, C6, C9, C11, C15 for both projected tools (accepted calls of other variants get rejected) |
| SM-P2 | projected schema no longer runs the original union (R2) | C7 for both (error shape changes: rejected by the handler with structuredContent) |
| SM-P3 | required = union of variant requireds instead of intersection (R3) | C4, C5, C11 `edit_mesh` |
| SM-P4 | variant hints omitted (R4) | C11, C13 for both |
| SM-P5 | variant hints list every variant for every field (R4, content) | C11, C13 for both |
| SM-P6 | conflicting field types silently merged into a union (R5) | G1 |
| SM-P7 | unsupported root construct published as empty object (R5/R7) | G1 |
| SM-P8 | startup check removed, only checked during registration (R7) | G1: `server started with <construct>` for every construct |
| SM-P8b | startup check moved behind the transport connection | G1: `transport was connected before the refusal: <construct>` and `injected streams were used before the refusal: <construct>` for every construct |
| SM-P9 | nested union not flattened (R6) | C1 (`forbidden keyword in projected schema: … at /properties/selection…`), C3, C4, C10, C11 `edit_mesh`; fix the exact set before the first run |
| SM-P13 | any `oneOf`/`anyOf`/`allOf`/`not`/`if`/`then`/`else`/`$ref`/`$dynamicRef` anywhere in a projected schema | C1 with keyword and JSON pointer, C11 |
| SM-P10 | projection object not strict | C2, C7, C11 for both |
| SM-P11 | projection uses `_zod`/`_def` | G2 |
| SM-P12 | first variant's field schema used instead of requiring equality (R5) | G1 |

For SM-P1, SM-P2, SM-P9 and SM-P13 the exact sets depend on the implementation shape. They must be
predicted and written down **before** the first S2 mutation run, and reviewed with it.

### Source anchors after the internal SDK adapter

The runner uses the repository sources directly. The three anchor updates preserve the original mutation intent and the exact expectation file:

| Mutation | Current injection | Unchanged check |
|---|---|---|
| SM-P7 | At the unregistered-root guard, return an empty strict object for a non-object schema instead of refusing it. The old union-only guard was replaced when registered object roots were added. | G1 detects all six unsupported roots that now reach startup. |
| SM-P11 | Read the private Zod property immediately before the registered-root projection, preserving the projection expression. | G2 detects the forbidden private API without requiring a behavior change. |
| SM-P8b | Import the real SDK STDIO transport in the injected code, then connect it before reporting the catalog refusal. Production source no longer imports the transport at this site. | The prototype guard and injected-stream counters still observe the premature SDK connection. |

## Controls required on every run

At least: a no-op change, a process exiting 1 without a report, an import failure, an abort,
and one real but unrelated defect. Each is judged against **all** expectations.
