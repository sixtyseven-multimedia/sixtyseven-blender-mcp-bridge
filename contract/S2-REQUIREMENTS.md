# Binding requirements for S2

## Positive list of supported schema constructs

**Binding (review decision):** S2 supports only the schema constructs on a positive list. Every construct that is
not on the list makes the server refuse to start, before the transport is connected and without any `listen()`, with an error naming the tool.
The implementation must not be a negative list of known bad constructs: anything unknown is refused.
This applies to the runtime schema that is about to be projected, at every depth.

G1 in this contract checks the behaviour with a **sample** of 12 unsupported and 3 supported constructs.
Passing G1 does not by itself show that the implementation is a positive list; that is verified in the S2 review.

## Proposed content of the list (PROPOSAL, to be approved before S2)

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
