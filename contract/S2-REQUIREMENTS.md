# Binding requirements for S2

## Positive list of supported schema constructs

**Binding (review decision):** S2 supports only the schema constructs on the positive list. At every depth of
the runtime schema under projection, an unsupported construct identifiable through public Zod APIs makes the
server refuse to start before the transport connects or calls `listen()`, with an error naming the tool.

Coercion and type-preserving transformations such as `overwrite`, `trim` and case conversion are outside the
positive list. Public Zod introspection does not reliably reveal all of them. The Owner approved a test-time
change guard for this boundary on 2026-12-05. It does not guarantee startup refusal for these constructs.

The regular CI unit test pins LF-normalized hashes of the two reviewed schema sources, the resolved Zod
release and the exact projected-tool names and schema identities in both catalog modes. The source set
covers the current local schema dependencies. Review the positive list and expand the pinned set whenever
a change adds a relevant transitive schema dependency. Update pins only after a documented review. CI
compares the pins and never rewrites them. An unreviewed pin update or a build that bypasses the test is
outside the protection of this guard.

G1 checks representative supported and unsupported constructs. Passing G1 alone does not establish
conformance with the positive list.

## Approved positive list

Derived by reading the two current union sources (`addModifierSchema` in
`src/bridge/schemas.ts` and `editMeshSchema` in `src/bridge/mesh-schemas.ts`). It names what they use today
and nothing else.

| Position | Construct | Allowed refinements of it |
|---|---|---|
| tool root | discriminated union of strict objects with one literal discriminator | custom `refine` on the whole union (`edit_mesh`) |
| field | string | min length, max length, regular expression, custom `refine`, `describe` |
| field | number | finite, integer, minimum, maximum |
| field | boolean | none |
| field | enum of strings | none |
| field | array of an allowed field construct | min items, max items, exact length, custom `refine` |
| field | nested discriminated union of strict objects with one literal discriminator | same rules, recursively |
| field wrapper | optional | around an allowed field construct |
| field wrapper | default | around an allowed field construct; never published, stated in the variant hint |

Fields with the same name in several variants must be identical in construct and constraints, otherwise refuse.

Not on the list, therefore refused, includes: non-discriminated union, intersection, transform, pipe,
preprocess, lazy, record, map, tuple, nullable, any, unknown, non-strict or passthrough variant objects,
and every construct added by a later Zod version until it is listed deliberately.

Object schemas of tools that need no projection are not changed by S2. How far the positive list also applies
to them is **not decided**.

## Published projection

No `oneOf`, `anyOf`, `allOf`, `not`, `if`, `then`, `else`, `$ref` or `$dynamicRef` at any depth (contract rule C1),
and no `default` (C9).
