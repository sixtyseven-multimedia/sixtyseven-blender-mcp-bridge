# Visual preview

`blender_show_preview` is enabled by default. Set `BLENDER_PREVIEW_UI=off` in the STDIO server environment to disable its tool and UI resource, then restart the server and refresh discovery. An invalid value prevents startup. Initialization and discovery do not start renders, transmit image data or change the scene. Clients without MCP Apps can still initialize, list tools and use the ordinary tools, including `blender_render_preview`.

Build with `npm run build` and ship the complete `dist/ui/`, including license notices. The server reads its UI bundle independent of the working directory. With preview enabled, a missing bundle prevents startup. Update the Blender add-on as well as STDIO for the new modeling views.

## Views

- `scene` uses the active or explicitly named camera and the scene render engine. It is the default.
- `solid`, `matcap`, `wireframe` and `solid_wire` render bounded copies of visible base meshes with Workbench. Matcap uses the bundled clay-brown light. Active modifiers and shape keys in focused objects are rejected. Modeling-view copies may omit smooth or sharp shading settings, so surface shading can differ from the scene-camera view.
- Modeling views default to `iso` and also accept `front`, `back`, `left`, `right` or `top`. Supply up to 32 distinct `focus_names` to select visible meshes. Use `camera_name` only with `scene`.
- Both preview tools use the main-thread Blender queue. `blender_render_preview` returns a native MCP image. `blender_show_preview` supplies image bytes to the widget through result metadata.

When ready to share the displayed image, choose **Share image with model**, wait for the widget to report sharing, and then ask about the image in a separate message.

## Privacy and sharing

Displaying a preview already sends its image data to ChatGPT. A separate click uploads the displayed image and attaches its file ID for a subsequent message. This does not confirm model perception. OpenAI storage and deletion behavior is not guaranteed here. The UI does not request Library storage.

The tool publishes only bounded numeric metadata, MIME type, a UUID request ID and fixed warnings/error texts. It omits camera names and bridge error details. JPEG signature, canonical Base64, decoded size (at most 256 KiB) and metadata ranges are checked server-side for widget previews. Full decoding and displayed dimensions are checked in the UI; the UI also verifies the image hash before sharing. The browser uses inline bundled code and a data URL with no external CSP domains.

Each UI instance has its own image hash, uploaded file ID and state. A successful upload followed by an unconfirmed state update is shown separately. Clicking retry reuses that file ID. Reload restores a readable matching widget state; it never triggers an upload. A session-storage marker is only a warning about a possible previous transfer, not proof of successful sharing. If storage is unavailable and widget state cannot be written/read, the file ID may be lost after reload; the next explicit upload may duplicate a transfer. Missing image data is shown as unavailable, not as a persistence success.

### Shared preview (`share_with_model`)

`blender_show_preview` with `share_with_model: true` keeps the widget display unchanged and also returns the same JPEG as an MCP image content block in the same result. The model and the user then see one render without a click or a further message. The default is `false`, so the interactive widget behaves exactly as before unless the switch is set. Structured content stays free of image data.

In ChatGPT the tool result arrives as `content_items` or, in some host runs, as `content` (R03 N-L3, 19 December 2026). The model perceives the image only when it passes each item of type `image` on as an image, for example `const blocks = r.content_items ?? r.content ?? []; for (const c of blocks) if (c.type === "image") image(c);`. Printed as text it sees metadata only. On 16 December 2026 this was verified blind in an isolated probe (9/9 markers plus defect position, and a four-round autonomous correction loop).

`blender_render_preview`, `blender_show_preview` and `blender_get_export` publish no `outputSchema`. For tools that declare one, ChatGPT's code mode returns only the structured content and drops the image content items: in a blind A/B test on 16 December 2026 the same payload reached the model without a schema (2/2) and never with one (0/2). On 19 December 2026 the R03 host acceptance showed the same loss for `blender_get_export` with `preview_frame` (no image with a schema, while the two schemaless tools passed blind in both sizes), so it is published without a schema too. All three tools still return the same `structuredContent`.

Hosts without the required ChatGPT functions can display the image but cannot share it this way. Use `blender_render_preview` when native MCP image output is appropriate. Model perception of that native output also depends on the client. On 10 December 2026 Chatty received metadata only from a 1024 px native render, while the 2048 px JPEG shared through the widget reached the model.

## Known compatibility limits

- The provisional ChatGPT widget profile uses JPEG, up to 2048 px per side, 512 px by default and a 256 KiB encoded-image budget. The UI rejects PNG before rendering. If necessary, Blender re-encodes the same render at lower JPEG quality. If it still exceeds the budget, request a smaller image or use `blender_render_preview`. Native MCP output supports JPEG and PNG up to 2048 px / 4 MiB.
- The 2048 px JPEG (115,741 bytes) reached the model in the live test. The 2048 px PNG trials ended with ChatGPT's conversation-length error, including the L4 case measured at 1.83 MiB in the local dry run. The trigger and the host threshold remain unconfirmed. The 256 KiB figure is a provisional operating budget.
- After changing the profile, update the ChatGPT app's tools, start a fresh chat and verify discovery. During the live test the old schema remained visible until that update.
- After enabling the tool, refresh the ChatGPT app's tools and confirm that `blender_show_preview` appears in its tool list. The H8.0 server advertises 39 tools with preview disabled and 40 with it enabled. In a live F4 run, the control returned to idle while the app still showed the 38-tool list. The tunnel log recorded no forwarded discovery request during that run.
- In a separate F4 run, two images were shared and correctly identified in one chat. ChatGPT later reported no callable Blender tool in the correction turn, and the tunnel recorded no forwarded request for that turn. A complete multi-image workflow with a correction cycle has therefore not been verified.
- F2 was accepted with documented limitations, including failed cases. F4 did not pass. Other clients, mobile use, maximum real upload sizes and long-term reliability remain unverified.

## Verification and references

Q1–Q10 and their scope are defined in the binding integration plan. `tests/fixtures/preview/off.json` records the pre-change baseline at `fb679968bee04e595ada60b7a66d9dd01584ae68`; `on.json` is a separate contract reference. References have no update command; edit them only as an explicitly reviewed contract change. Raw duplicate names are checked before map-based comparison. Tools are identified by name, never by operation.

Run `npm run build`, `npm run check`, and `npm run test:preview-ui` on Windows. The browser command uses an installed Edge and a local-file AppBridge test host; it needs no additional browser package or loopback sockets. This host is derived from the preserved prototype's AppBridge test approach and does not establish ChatGPT compatibility. The two browser negative controls target only the agreed Q6/Q7 criteria.

`tests/helpers/preview-fetch.mjs` is a test-only preloader used by the preview SDK/STDIO cases. It returns fixed fake bridge responses without sockets. It is never imported by production code. This verifies the complete MCP/SDK and handler path, but does not establish real Node-to-Blender connectivity. Existing socket-based regression remains a separate requirement.

The historical F3 run reproduced the pre-fix H7 baseline with preview disabled. The current [modeling input schema reference](TOOL_REFERENCE.md#modeling-input-schema-compatibility) describes the H7 fix and its verified scope. The separate preview contract tests cover `blender_show_preview`.

## Render gallery

ChatGPT shows at most one widget per output template and assistant turn. Several `blender_show_preview` calls in one turn therefore end up in one widget that is remounted with only the last result (verified 16 December 2026 in the isolated vision probe, cases V1 to V6: one widget for three calls of one tool, one widget for two tool names sharing the template, two widgets for two templates, one widget per turn across turns).

The server therefore keeps a bounded, in-memory history per gallery name. Each successful result carries the history in `_meta["blenderBridge/gallery"]` (`name`, `current`, `entries` with `id`, optional `slot` and `label`, `created_at`, `sha256`, dimensions and `base64`; the current entry omits `base64` because it travels in `blenderBridge/image`). The widget verifies each earlier entry (JPEG signature, size and SHA-256) before it shows it, offers previous/next buttons, arrow keys and a thumbnail strip, and opens on the result's own render. Sharing with the model always refers to that own render and is disabled while an earlier entry is shown. Because the history belongs to the stored tool result, a remounted widget shows the same gallery.

- `gallery` (default `recent`) groups renders; use a separate name such as `cameras` or `materials` for a comparison set.
- `slot` replaces the earlier entry with the same slot in place, for a deliberate update such as `before`/`after` or one entry per camera.
- `label` is a short caption shown in the widget.
- Limits: 12 entries and 1 MiB of image bytes per gallery, 30 minutes per entry, 8 galleries; the oldest entries go first, the current render is always kept. The history lives in the server process, is lost on restart and is shared by all chats served by that process.

When `share_with_model` is true the result also carries `_meta["blenderBridge/sharedWithModel"]: true`. The widget then states that the render was already returned to the model and hides the share button; manual sharing stays available when `share_with_model` is false. The Diagnostics section shows the widget instance, the number of results it received and how many gallery entries passed verification.

`structuredContent.gallery` tells the model the entry id, position, count and whether a slot was replaced; it never contains image data.

## Third-party components

`ui/preview/components.json` lists the four packages actually included by the browser bundler: ext-apps, MCP SDK, zod and zod-to-json-schema. Original license texts are retained in `ui/preview/licenses/`, copied into the distribution and embedded as inert JSON in each delivered HTML resource. The build rejects an unknown bundled package or changed version. ext-apps includes its original MIT/Apache-2.0 transition notice and license texts; no legal determination of individual contributions is implied.

Build-only additions are esbuild 0.28.2 (MIT, optional platform binary at the same version) and @standard-schema/spec 1.1.0 (MIT, type-only in this UI). React and React DOM are optional peers.
