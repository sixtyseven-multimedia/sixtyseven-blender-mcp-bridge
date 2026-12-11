# Contributing

Thanks for helping improve `blender-chatgpt-mcp`.

## Development

Use Node.js 20 or later.

```bash
npm ci
npm run check
npm run build
npm run package:addon
```

Run Blender 5.1+ smoke tests when Blender is installed locally:

```bash
npm run test:blender
```

## Safety Rules

- Do not add OpenAI API calls or `OPENAI_API_KEY` requirements.
- Do not commit `.env`, bridge tokens, Codex auth files, ChatGPT access tokens, API keys, rendered previews, `.blend` scene outputs, or `dist/`.
- Keep Blender operations allowlisted and typed. Do not add generic Python execution, shell execution, arbitrary `bpy.ops` dispatch, or unrestricted file paths.
- Keep compatibility work focused on Blender 5.1+ unless the project explicitly adds another supported version range.
- Keep the default network bind to loopback addresses.

## Pull Requests

Describe what changed, why it changed, and which checks you ran. Include screenshots or preview renders only when they are small and intentionally added as documentation assets.

## Admitting a shader node to H9 authoring

1. Reproduce the RNA inventory on the supported Blender build in a
   disposable scene. Record the build hash and the node's exact identifiers,
   modes and available sockets.
2. Establish allowed tree kinds, safe properties and enum values. Justify
   writable numeric bounds independently of Blender's RNA maxima. Classify
   unknown numeric sockets explicitly instead of inheriting raw bounds.
3. Review the allowlist generator and regenerate the pinned data. Confirm
   runtime introspection, publication invariants and numeric-policy
   evidence. Script nodes, executable content and unbounded asset
   references stay excluded.
4. Add focused graph tests for valid and invalid sockets, properties and
   link directions. Exercise dry run, replay and rollback as applicable.
   Re-run contract/C1 and the affected isolated Blender suites.
5. Update [the H9 ADRs](docs/H9_ADRS.md) if the decision changes, and
   prepare the evidence for independent review before release.
