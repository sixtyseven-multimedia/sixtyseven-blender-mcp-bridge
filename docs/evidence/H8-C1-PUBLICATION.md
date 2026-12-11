# H8 published input compatibility

The reference at `95b486c` exposed 54 tools over STDIO with preview enabled, but its private ChatGPT registration failed. D0 accepted the old 42-tool catalog twice on the same private tunnel. D1-A rejected six unchanged H8 definitions at 31,893 bytes. D4 kept all 54 tool names and simplified 12 published inputs, including `blender_analyze_geometry`. ChatGPT registered D4, and Chatty observed all 54 names without running a tool (Hippocampus #524–525). These controls establish an accepted input representation. The individual keyword responsible for rejection remains unknown.

The S2 contract checked the plain-object root for the whole catalog. Its recursive C1 check applied only to the tools on its original projection inventory. H8's structured-diagnostic tools entered the SDK through a separate publication path. That path serialized the original Zod schema, including nested branches. Catalog snapshots and hashes verified agreement with a reference that included those constructs. Runtime vectors verified what reached the bridge. They did not impose the recursive publication rule on the full catalog.

The fix projects only the established 12 published inputs. It presents branch field names and discriminator values in ordinary schema fields, with description hints for variant-specific parameters. The original handler, Zod parser, safety checks, output schemas, and argument forwarding are unchanged. Where the flat representation admits a combination that runtime rejects, the contract records the affected vectors and still requires rejection before bridge contact.

`npm test` checks the source catalog and `npm run build` checks the compiled catalog, both via MCP `tools/list` with the widget on and off. The checker uses the versioned allowlist in `contract/c1-published-input-keywords.json`. Its negative controls insert a nested `oneOf` and an unknown keyword; both must be rejected. Property names and literal values are distinct from schema keywords.

| Widget | Tools | MCP reply bytes | Full descriptor tokens, o200k / cl100k |
|---|---:|---:|---:|
| On | 54 | 154,895 | 39,378 / 38,304 |
| Off | 53 | 150,148 | 38,267 / 37,217 |

Reply sizes exclude the trailing LF. Token counts are for compact JSON arrays of complete tool descriptors, using tiktoken 0.12.0. The largest descriptor is `blender_add_modifier` at 11,703 bytes. Comparing this catalog with the H8 baseline shows identical tool order and identical fields outside the 12 projected inputs, including every output schema. Compared with D4, the durable projection also publishes variant hints and retains requirements shared by all branches.
