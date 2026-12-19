# Security

## Threat Model

The model can produce untrusted arguments. The connector controls a local desktop application, so every input is treated as hostile until validated.

## Trust Boundaries

- Codex, ChatGPT, and MCP tool arguments are untrusted.
- The local MCP server is trusted only to validate and forward typed operations.
- The Blender bridge validates again before queuing operations.
- Blender's `bpy` API is reached only on Blender's main thread.

## Controls

- No arbitrary code execution: no Python source, shell source, Blender operator names, module names, property paths, arbitrary attributes, eval, exec, terminal, or command tools.
- Localhost only: Blender bridge binds to `127.0.0.1`; the MCP server uses STDIO, opens no network listener and accepts only `127.0.0.1` as bridge address.
- Access boundary: whoever may start the server with the token file, or use the tunnel or connector in front of it, can use all tools. The server does not separate chats or users.
- Bridge token: high-entropy bearer token, constant-time comparison, never logged.
- Secure MCP Tunnel: connects ChatGPT to the local STDIO server without making Blender public.
- File sandbox: save-copy, save-as, export and material-library targets are relative paths under the configured project root, with symlink and traversal checks. New files are reserved with an operating-system lock on a `.bridge-lock` sidecar file that the writer holds for the whole save. A living writer is never taken over, a crashed one releases it automatically, and Blender never rotates an existing `.blend1` backup away. The lock protects against other bridge writers; a foreign program that writes the same name without this protocol is only caught by the existence check right before the save. The `.blend1` backup guarantee therefore holds only for cooperating writers: a foreign program that creates the target after that check (for example during Blender's save handlers) can make Blender rotate its file into `.blend1` and displace an existing backup. The Bridge creates a sidecar empty and never writes, empties or removes it, on any platform: any write or content check before a change leaves a window in which a foreign writer could add bytes that the change would destroy. Sidecars therefore stay next to saved files. The next Bridge writer takes over a sidecar that is empty or holds the marker of older Bridge builds or a part of it, without writing to it; a sidecar with any other content is left untouched and the save is refused until someone removes it. On Windows the lock covers the sidecar's first byte, so while a save holds an empty sidecar the system refuses a foreign write into it; the foreign program gets the error and nothing it wrote is lost. Timing matters for a foreign write that lands on a new sidecar between its exclusive creation and the lock: those bytes are kept, and that first save still succeeds because the Bridge does not read a sidecar it has just created. The next save to the same name, even with the target file gone, sees the foreign content and is refused with `TARGET_ALREADY_EXISTS`, so nothing is lost silently.
- Scene boundary: object tools act only on the active scene and refuse objects that other scenes share (`OBJECT_SHARED_ACROSS_SCENES`); a rejected call changes nothing. See the scene boundary section of the tool reference.
- Resource limits: request size, object count, material slots, preview dimensions, samples, timeouts, queue depth, and image payload size are bounded.
- Destructive tools: deletion and modifier removal are separate tools, annotated destructive, validate exact names, and push undo checkpoints where supported.
- Logging: structured audit lines include request ID, operation, duration, success/failure, and sanitized code only.
- No OpenAI API key: do not put `OPENAI_API_KEY` in `.env` or in a client configuration; the Blender token is a local bridge secret, not a model credential.

## Prompt Injection

Scene names, object names, material names, and file names can contain misleading text. The MCP server instructions tell the model to inspect first, use exact names, and trust only successful tool results.

## Unsupported

Public hosting, shared multi-user deployment, OAuth delegation, and production authorization are not implemented in the MVP. Rotate the Blender token after suspected exposure.

## H8-Werkzeuggrenzen

Neue Variante-, Modifier- und Körperaufrufe arbeiten mit festen Parametern, Blender-Data-API und BMesh. Der Stand in [Modellieren](MODELING.md) erweitert den bestehenden, begrenzten Werkzeugkatalog. Er benötigt keine weiteren freigegebenen Blender-Operatoren. Eingabe- und Geometriebudgets begrenzen den Umfang einzelner Aufrufe.

## H9 asset and shader boundaries

Texture import accepts bounded relative names below project `textures/`.
The resolver checks the canonical path and opened file identity, then
validates extension, container signature and dimensions before passing
the captured bytes to Blender. Pack rechecks the digest of file-backed
images. Graph authoring binds image nodes to exact managed image names
and rejects node classes outside its authoring allowlist. Library saves
use a new file under `materials/`.

UV writes require Object Mode for the target and its shared users and
refuse shape-key meshes. The operators run on a disposable copy. The
existing Join operation requires matching UV layouts and refuses
unsupported attributes, including H9 face tags. For a combined workflow,
finish Join before authoring face tags on the result.
