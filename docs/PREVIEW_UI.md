# Experimental preview UI

The experimental `blender_show_preview` tool is disabled by default. To opt in, set `BLENDER_PREVIEW_UI=on` in the environment of the STDIO server process and restart it. The accepted values are `on` and `off`; an invalid value prevents startup. The setting applies to every client using that process, without client capability negotiation.

Build with `npm run build`. Ship the complete `dist/ui/` directory, including `THIRD_PARTY_NOTICES.txt`, `components.json` and `licenses/`. The server reads `dist/ui/preview.html` relative to its program, independently of the working directory. When enabled, a missing HTML bundle refuses startup. No Blender add-on update is needed.

The existing `blender_render_preview` keeps its native MCP image output, including its historical small-image duplication. The optional tool uses the same render operation, input schema, timeout, cancellation and existing retry behavior, then returns image bytes only in result `_meta`. The shared render core is transport-neutral; OpenAI upload/state APIs exist only in the browser UI. The `openai/outputTemplate` descriptor is a compatibility alias.

## Privacy and sharing

Displaying a preview already sends its image data to ChatGPT. A separate click uploads the displayed image and attaches its file ID for a subsequent message. This does not confirm model perception. OpenAI storage and deletion behavior is not guaranteed here. The UI does not request Library storage.

The tool publishes only bounded numeric metadata, MIME type, a UUID request ID and fixed warnings/error texts. It omits camera names and bridge error details. PNG/JPEG signature, canonical Base64, decoded size (at most 2 MiB) and metadata ranges are checked server-side. Full decoding and displayed dimensions are checked in the UI; the UI also verifies the image hash before sharing. The browser uses inline bundled code and a data URL with no external CSP domains.

Each UI instance has its own image hash, uploaded file ID and state. A successful upload followed by an unconfirmed state update is shown separately. Clicking retry reuses that file ID. Reload restores a readable matching widget state; it never triggers an upload. A session-storage marker is only a warning about a possible previous transfer, not proof of successful sharing. If storage is unavailable and widget state cannot be written/read, the file ID may be lost after reload; the next explicit upload may duplicate a transfer. Missing image data is shown as unavailable, not as a persistence success.

Hosts without the required ChatGPT functions can display the image but cannot share it this way. Use `blender_render_preview` when native MCP image output is appropriate. Model perception of that native output also depends on the client.

## Known compatibility limits

- After enabling the tool, refresh the ChatGPT app's tools and confirm that `blender_show_preview` appears in its tool list. The local server advertises 38 tools with preview disabled and 39 with it enabled. In a live F4 run, the control returned to idle while the app still showed the 38-tool list. The tunnel log recorded no forwarded discovery request during that run.
- In a separate F4 run, two images were shared and correctly identified in one chat. ChatGPT later reported no callable Blender tool in the correction turn, and the tunnel recorded no forwarded request for that turn. A complete multi-image workflow with a correction cycle has therefore not been verified.
- F2 was accepted with documented limitations, including failed cases. F4 did not pass. Other clients, mobile use, maximum real upload sizes and long-term reliability remain unverified.

## Verification and references

Q1–Q10 and their scope are defined in the binding integration plan. `tests/fixtures/preview/off.json` records the pre-change baseline at `fb679968bee04e595ada60b7a66d9dd01584ae68`; `on.json` is a separate contract reference. References have no update command; edit them only as an explicitly reviewed contract change. Raw duplicate names are checked before map-based comparison. Tools are identified by name, never by operation.

Run `npm run build`, `npm run check`, and `npm run test:preview-ui` on Windows. The browser command uses an installed Edge and a local-file AppBridge test host; it needs no additional browser package or loopback sockets. This host is derived from the preserved prototype's AppBridge test approach and does not establish ChatGPT compatibility. The two browser negative controls target only the agreed Q6/Q7 criteria.

`tests/helpers/preview-fetch.mjs` is a test-only preloader used by the preview SDK/STDIO cases. It returns fixed fake bridge responses without sockets. It is never imported by production code. This verifies the complete MCP/SDK and handler path, but does not establish real Node-to-Blender connectivity. Existing socket-based regression remains a separate requirement.

The historical F3 run reproduced the pre-fix H7 baseline with preview disabled. The current [modeling input schema reference](TOOL_REFERENCE.md#modeling-input-schema-compatibility) describes the H7 fix and its verified scope. The separate preview contract tests cover `blender_show_preview`.

## Third-party components

`ui/preview/components.json` lists the four packages actually included by the browser bundler: ext-apps, MCP SDK, zod and zod-to-json-schema. Original license texts are retained in `ui/preview/licenses/`, copied into the distribution and embedded as inert JSON in each delivered HTML resource. The build rejects an unknown bundled package or changed version. ext-apps includes its original MIT/Apache-2.0 transition notice and license texts; no legal determination of individual contributions is implied.

Build-only additions are esbuild 0.28.2 (MIT, optional platform binary at the same version) and @standard-schema/spec 1.1.0 (MIT, type-only in this UI). React and React DOM are optional peers.
