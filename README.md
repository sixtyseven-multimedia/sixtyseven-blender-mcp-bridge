# blender-chatgpt-mcp

Control a local Blender scene from Codex or ChatGPT through MCP.

This project lets an AI assistant inspect your open Blender scene, create objects, edit materials, set cameras and lights, render previews, and save safe copies of your `.blend` file. Everything runs on your own computer.

## Read This First

- You do not need an OpenAI API key.
- Do not put `OPENAI_API_KEY` in this project.
- Do not put any ChatGPT, Codex, or OpenAI account token in this project.
- The only token this project uses is `BLENDER_BRIDGE_TOKEN`. It is a local password between the MCP server and Blender on your own computer.
- The default setup uses `127.0.0.1`, which means your own machine only.

For Codex, sign in with ChatGPT so usage follows your Codex/ChatGPT plan quota. This project does not call the OpenAI Platform API.

## What You Are Installing

There are two local pieces:

1. A Blender add-on that opens a private local bridge inside Blender.
2. A small Node.js MCP server that Codex or ChatGPT can talk to.

The path looks like this:

```text
Codex
  -> local MCP server (STDIO, started by Codex)
  -> local Blender bridge at http://127.0.0.1:8765
  -> Blender
```

Optional ChatGPT connector setups can use Secure MCP Tunnel, but Codex local setup does not need a tunnel.

## How This Relates To Blender Lab MCP

Blender also has a Blender Lab MCP Server:

```text
https://www.blender.org/lab/mcp-server/
```

That project is a powerful general-purpose MCP server for exploring Blender through the Python API. Blender's own page warns that it can execute LLM-generated code in Blender without guards.

This project is intentionally more conservative. It exposes fixed tools with typed inputs, bounded file access, a localhost-only bridge, and no arbitrary Python or shell execution. Use Blender Lab MCP when you want broad Python API exploration. Use this project when you want a safer Codex-oriented local bridge for common scene operations.

## What You Need

Install these first:

- Blender 5.1 or newer
- Node.js 20 or newer
- Codex CLI or Codex IDE extension, signed in with ChatGPT

This project targets Blender 5.1 or newer and is tested with Blender 5.1.2. Older Blender 3.x and 4.x releases are not supported.

On macOS, Blender is usually installed at `/Applications/Blender.app`. The helper scripts can find that automatically.

## Download This Project

If you are using Git:

```bash
git clone https://github.com/bakaroart/blender-chatgpt-mcp.git
cd blender-chatgpt-mcp
```

If you downloaded a ZIP from GitHub, unzip it, then open Terminal in the unzipped folder.

## Step 1: Install Project Dependencies

Run this once:

```bash
npm install
```

Then build the server and package the Blender add-on:

```bash
npm run build
npm run package:addon
```

This creates:

```text
dist/blender_chatgpt_bridge.zip
```

## Step 2: Install The Blender Add-On

Open Blender.

In Blender:

1. Open Preferences.
2. Go to Add-ons.
3. Choose Install from Disk.
4. Select `dist/blender_chatgpt_bridge.zip`.
5. Enable `Blender MCP Bridge`.

Then open the add-on preferences:

1. Set Project Root to this project folder.
2. Click Generate Token.
3. Click Copy Token.

Keep Blender open.

## Step 3: Create A Protected Token File

The MCP server reads the bridge token from a protected file. It does **not** read `.env`. Before it starts, it checks that only your account, SYSTEM and the Administrators group have access to the file and to its folder, and refuses to start otherwise.

On Windows, in PowerShell, create a new folder and restrict it **before** the token goes in:

```powershell
$dir = "$env:LOCALAPPDATA\BlenderBridge"
New-Item -ItemType Directory $dir
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls $dir /inheritance:r /grant:r "*${sid}:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F"
icacls $dir
```

The last command must list exactly two entries (your account and SYSTEM), none of them inherited. Then create the file, paste only the token you copied from Blender, save, and clear your clipboard:

```powershell
notepad "$dir\bridge-token.txt"
```

The file may end with at most one line break. It must be on a local fixed NTFS drive, and neither the path nor its parent folders may be links, junctions or `subst` drives.

On macOS and Linux the file and its folder must belong to you and must not be accessible to group or others (for example folder mode `700`, file mode `600`). This path has not been verified on real macOS or Linux machines.

The server also accepts `BLENDER_BRIDGE_TOKEN` from its process environment instead of the file. That is meant for tests and short-lived environments. Set exactly one of the two, and never write the token value into a client or tunnel configuration.

Do not add `OPENAI_API_KEY`. Do not add any OpenAI account secret.

## Step 4: Start The Blender Bridge

You can start the bridge from Blender or from Terminal.

### Option A: Start From Blender

In Blender:

1. Open the 3D View sidebar.
2. Open the MCP Bridge tab.
3. Click Start MCP Bridge.

### Option B: Start From Terminal

On macOS, you can also use the helper script. Only this script reads a local `.env` file; the MCP server does not. Copy the example file:

```bash
cp .env.example .env
```

Open `.env` in a text editor, replace the `BLENDER_BRIDGE_TOKEN` placeholder with the token you copied from Blender, and save. Then run:

```bash
npm run bridge:blender
```

This opens Blender and starts the bridge using the token in `.env`.

## Step 5: How The MCP Server Starts

The MCP server speaks **STDIO only**. It opens no network port. Your MCP client starts it as a child process:

```text
node /path/to/this/project/dist/stdio.js
```

The client has to provide `BLENDER_BRIDGE_TOKEN_FILE` with the absolute path of your token file in the server's environment. You do not keep a separate server window open. (`npm run start` runs the same program, but it only waits for MCP messages on standard input.)

Optional settings: `BLENDER_BRIDGE_URL` (default `http://127.0.0.1:8765`, only `127.0.0.1` is accepted), `BLENDER_COMMAND_TIMEOUT_MS`, `BLENDER_RENDER_TIMEOUT_MS` and `LOG_LEVEL`. Log messages go to standard error.

## Step 6: Check That Everything Is Connected

First check the Blender bridge:

```bash
curl http://127.0.0.1:8765/healthz
```

Then connect your client (Step 7) and ask it to call `blender_get_status`. It reports whether the Blender bridge is reachable and accepts the token:

- `BRIDGE_UNAVAILABLE`: start the bridge in Blender.
- `AUTH_INVALID`: put the current token from Blender into your token file and restart the MCP server.

If the server does not start at all, look for a `config_refused` line on standard error. Its `reason` field says which check failed; `token_protection_...` means the token file or its folder is not restricted as described in Step 3.

## Step 7: Connect Codex

This repository includes a project-scoped Codex config with a commented STDIO example:

```text
.codex/config.toml
```

Copy the block below into that file or into your user config (often `~/.codex/config.toml`) and adjust both paths:

```toml
[mcp_servers.blender_chatgpt]
command = "node"
args = ["C:/path/to/repository/dist/stdio.js"]
env = { BLENDER_BRIDGE_TOKEN_FILE = "C:/path/to/protected-folder/bridge-token.txt" }
startup_timeout_sec = 20
tool_timeout_sec = 120
default_tools_approval_mode = "prompt"
```

Start a new Codex session so Codex loads the config. In the Codex terminal UI, run:

```text
/mcp
```

You should see the Blender MCP server listed. If Codex runs the server under a separate sandbox account, that account cannot read your restricted token file; this combination has not been verified.

## Step 8: Try It In Codex

With Blender open and the Blender bridge running, ask Codex something like:

```text
Use the Blender MCP tools to inspect the scene, create a blue cube, add a camera and light, render a preview, and save a copy.
```

Keep tool approval set to prompt mode at first. This gives you a chance to review actions before Codex changes Blender.

## Optional: Run The Built-In Demo

The demo changes the open scene and deletes its own earlier objects. It runs only in a dedicated throwaway scene: set `BLENDER_THROWAWAY_CONFIRM=1`, `BLENDER_THROWAWAY_BLEND` to that scene file (named like `wegwerf-<id>.blend`) and `BLENDER_BRIDGE_TOKEN_FILE`, build the project, and run:

```bash
npm run demo:mcp
```

It starts the built server itself over STDIO, uses the same MCP tools Codex uses, renders a preview, and saves a `.blend` copy under `dist/`.

## Optional: Use With ChatGPT Connector

Codex local setup is the simplest path. ChatGPT connector setup is optional and requires whatever ChatGPT developer/custom connector capability is available to your account or workspace. It uses Secure MCP Tunnel, whose client starts this STDIO server itself. See [ChatGPT setup](docs/CHATGPT_SETUP.md).

## What The Tools Can Do

The MCP server exposes fixed, typed Blender tools for:

- Getting Blender status and scene summaries
- Creating primitives like cubes, planes, spheres, cylinders, cones, and torus meshes
- Duplicating, renaming, transforming, hiding, and deleting exact object names
- Creating and assigning materials
- Inspecting registered shader node capabilities
- Inspecting typed socket defaults, constraints and write eligibility
- Creating and updating lights
- Creating or updating cameras
- Setting world background
- Rendering bounded previews
- Saving safe `.blend` copies under the configured project root

The server does not expose arbitrary Python execution, shell execution, unrestricted file access, generic Blender operator dispatch, or wildcard object deletion.

## Stopping Everything

Your MCP client ends the server by closing the connection when the client or the tunnel stops. If you started it yourself in a terminal, press `Ctrl+C`.

To stop the Blender bridge, either click Stop MCP Bridge in Blender or close Blender.

## Updating Later

After pulling a new version from GitHub:

```bash
npm install
npm run build
npm run package:addon
```

Then reinstall `dist/blender_chatgpt_bridge.zip` in Blender.

## Troubleshooting

### `npm install` fails

Make sure Node.js 20 or newer is installed:

```bash
node --version
```

Also make sure you are connected to the internet, because `npm install` downloads packages from the public npm registry.

If `npm install` was interrupted and a later run mentions `ENOTEMPTY`, remove the half-installed dependency folder and run it again:

```bash
rm -rf node_modules
npm install
```

In restricted Codex or sandboxed terminal environments, npm might not be allowed to write to the normal `~/.npm` cache folder. In that case, keep the cache inside the project folder:

```bash
npm install --cache ./.npm-cache
```

### Blender cannot be found

On macOS, install Blender in `/Applications`. If Blender is somewhere else, set `BLENDER_BIN` to the Blender executable path before running helper scripts.

### `npm run test:blender` crashes Blender

The Blender smoke test is mainly for contributors. If Blender exits before printing any `SMOKE TEST FAILED` message and writes a `blender.crash.txt` file, first check whether Blender itself can run in background mode:

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python-expr 'print("Blender background mode works")'
```

If that command also crashes, it is a local Blender/background-mode issue rather than an MCP bridge setup issue. Open Blender normally and continue with the add-on setup from Step 2.

### `blender_get_status` reports `BRIDGE_UNAVAILABLE`

Blender is not reachable. Open Blender and start the MCP Bridge from the sidebar, or run:

```bash
npm run bridge:blender
```

### `blender_get_status` reports `AUTH_INVALID`

The token in your token file does not match Blender. Generate or copy the token from Blender again, put it into the token file (Step 3), and restart the MCP server through your client.

### Codex does not show the Blender server

Restart Codex, then run:

```text
/mcp
```

If it still does not appear, check the paths in the MCP config block from Step 7 and look for a `config_refused` line in the server's standard error output.

### Preview rendering fails

Try a smaller render size or fewer samples. The preview tool intentionally has size and timeout limits.

## Development Commands

For contributors:

```bash
npm run lint
npm run typecheck
npm test
npm run test:integration
npm run check
```

Run Blender smoke tests when Blender is installed:

```bash
npm run test:blender
```

## If You Fork Or Contribute

Normal users do not need to do anything in this section.

If you fork this repository, open a pull request, or publish your own changes, keep private local files out of GitHub. Check that these files and folders are not committed:

- `.env`
- `dist/`
- `node_modules/`
- `.npm-cache/`
- rendered previews
- personal `.blend` outputs
- Codex or ChatGPT auth files
- OpenAI API keys or access tokens

The included `.gitignore` already ignores the common local outputs, but it is still worth checking before you push.

## More Documentation

- [Codex setup](docs/CODEX_SETUP.md)
- [Blender add-on installation](docs/INSTALL_BLENDER_ADDON.md)
- [Tool reference](docs/TOOL_REFERENCE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security details](docs/SECURITY.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)

## Experimental visual return channel

The experimental `blender_show_preview` UI is disabled by default (`BLENDER_PREVIEW_UI=off`). Set `BLENDER_PREVIEW_UI=on` to opt in. In ChatGPT, a connector refresh can leave the tool unavailable, and a later turn can lack access to Blender tools even after successful image sharing. The existing native render tool remains available. See [preview setup, compatibility limits and privacy](docs/PREVIEW_UI.md).
