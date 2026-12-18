# Frozen preview references

Base: `fb679968bee04e595ada60b7a66d9dd01584ae68`.

`off.json` was recorded from a newly built, unchanged base server over real STDIO before source edits. It includes the complete tools returned by discovery and the initialized capability set. The recording contacted no Blender instance. `initialize.json` preserves the full accepted initialize result from the Phase 4 evidence `publikation-endstand.json` (same base), complementing that capability recording.

`on.json` was written from the binding contract, not exported from the new tool definition or output schema. Its input schema and annotations come from the existing render reference. The actual publication is compared with this independently maintained expectation. There is no automatic reference-update command. A future intentional change requires reading and approving the explicit reference diff.

Procedural deviation to review: the optional-tool reference was written after the first unregistered drafts of `render-core.ts` and `preview-ui.ts`, before catalog registration and the remaining implementation. Its construction did not import either file. The base reference was recorded before any source change. This timing does not meet the plan's strict ordering for the new entry and must not be described as having done so.

The reference hashes cover LF bytes, enforced by `.gitattributes`. Historical H7 data is not modified. The small new contract checker adopts bidirectional inventory comparison and checks duplicate names before any map conversion.

B-1 correction: `error-messages.json` and the explicit message enum in `on.json` were written manually from the contract before editing the product mapping, then committed separately. No product import or schema export generated either expectation. Node's SHA-256 implementation was used only to calculate the updated `on.sha256` and the new expectation checksum. `off.json` remains unchanged.

Release 1.0.0 (audit R01): the only change to `initialize.json` is `serverInfo.version` from 0.1.0 to 1.0.0; `initialize.sha256` was recalculated over the LF bytes. Nothing else in the reference changed.
