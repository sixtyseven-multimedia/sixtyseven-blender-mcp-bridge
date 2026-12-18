<p align="center">
  <img src="branding/readme-banner.webp" alt="MCP Bridge for Blender — From imagination to geometry" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Blender-5.1%2B-E87D0D?logo=blender&logoColor=white" alt="Blender">
  <img src="https://img.shields.io/badge/MCP-STDIO-367CB5" alt="MCP STDIO">
  <img src="https://img.shields.io/badge/Tools-40-E87D0D" alt="MCP Tools">
  <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License">
</p>

<h3 align="center">Your ideas. Native Blender.</h3>

<p align="center">
  Connect your AI assistant to Blender and turn conversations into real, editable 3D geometry.
</p>

<p align="center">
  <a href="#getting-started">Getting Started</a> ·
  <a href="docs/TOOL_REFERENCE.md">Tool Reference</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a> ·
  <a href="docs/TROUBLESHOOTING.md">Support</a>
</p>

---

## From imagination to geometry

MCP Bridge for Blender connects AI assistants to a locally running Blender instance through the Model Context Protocol.

Describe an idea, explore its geometry, refine materials, adjust lighting and compose your scene. The bridge translates supported requests into native Blender operations, creating real objects that remain editable in your own workspace.

Your assistant becomes a creative partner. Blender remains your creative environment.

## Features

| Capability          | Description                                                                        |
| ------------------- | ---------------------------------------------------------------------------------- |
| Geometry & Modeling | Create primitives, custom meshes and editable geometry variants.                   |
| Curves & Profiles   | Build splines, sweeps, custom profiles and lofted surfaces.                        |
| Geometry Analysis   | Inspect topology, evaluate meshes and perform bounded Boolean operations.          |
| Materials & Shaders | Create and assign materials, inspect node graphs and discover shader capabilities. |
| Lighting & Cameras  | Compose scenes with adjustable lights, cameras and world settings.                 |
| Scene Management    | Inspect, duplicate, rename, transform and organize objects.                        |
| Render Previews     | Render images directly from the active Blender scene.                              |
| Visual Feedback     | Interactive preview sharing with compatible hosts.                    |
| File Management     | Save copies of your Blender project within configured file boundaries.             |

80 MCP tools by default, including interactive preview. Explicitly disabling interactive preview exposes 79 tools.

Explore the [complete tool reference](docs/TOOL_REFERENCE.md).

## Independent by design. Connected by choice.

The bridge is designed around local execution, explicit capabilities and clearly defined boundaries.

- Native Blender objects rather than proprietary geometry formats.
- Local STDIO-based MCP server.
- Authenticated localhost connection to Blender.
- Typed and bounded tool operations.
- No arbitrary Python or shell execution.
- No OpenAI API key required.
- No mandatory cloud service for local MCP operation.

Compatible remote AI assistants may require their own connection services and may receive scene information or rendered images when tools are invoked.

## Architecture

```mermaid
flowchart LR
    A["Local MCP Client"] -->|STDIO| C["MCP Server"]
    B["ChatGPT"] --> T["Secure MCP Tunnel"]
    T -->|STDIO| C
    C -->|Authenticated Local HTTP| D["Blender Add-on"]
    D --> E["Blender Scene"]
```

The integration consists of two local components:

- A Python add-on running inside Blender.
- A TypeScript MCP server started by the connected client.

The MCP server exposes fixed tools and communicates with the Blender add-on through an authenticated loopback connection.

Blender operations execute on Blender's main thread.

Read more in the [architecture documentation](docs/ARCHITECTURE.md).

## Getting Started

### Requirements

- Blender 5.1 or newer.
- Node.js 22.x from 22.13.0, 24.x, or 26.x.
- npm.
- Python 3 for packaging the Blender add-on.
- An MCP-compatible client.

Blender 3.x and 4.x are not supported.

### Step 1: Download and build

```bash
git clone https://github.com/sixtyseven-multimedia/sixtyseven-blender-mcp-bridge.git
cd sixtyseven-blender-mcp-bridge

npm ci
npm run build
npm run package:addon
```

The generated Blender add-on is located at:

```text
dist/blender_chatgpt_bridge.zip
```

On Windows, if necessary, use the Python launcher:

```powershell
py -3 scripts/package_addon.py
```

### Step 2: Install the Blender add-on

1. Open Blender.
2. Navigate to Edit → Preferences → Add-ons.
3. Choose Install from Disk.
4. Select the generated add-on ZIP.
5. Enable Blender MCP Bridge.
6. Configure your project root directory.
7. Generate and copy the bridge token.

See the [installation guide](docs/INSTALL_BLENDER_ADDON.md).

### Step 3: Create a protected token file

The bridge token authenticates communication between the local MCP server and Blender.

It is not an OpenAI API key or an account credential.

The MCP server reads the token from a protected file through the `BLENDER_BRIDGE_TOKEN_FILE` environment variable.

On Windows, create a new protected directory before storing the token:

```powershell
$dir = "$env:LOCALAPPDATA\BlenderBridge"
New-Item -ItemType Directory $dir
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
icacls $dir /inheritance:r /grant:r "*${sid}:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F"
icacls $dir
```

Verify that only your account and SYSTEM have access, with no inherited entries.

Create the token file:

```powershell
notepad "$dir\bridge-token.txt"
```

Paste only the token generated by Blender, save the file and clear your clipboard.

The token file must reside on a local fixed NTFS drive. Its path and parent directories must not use links, junctions or substituted drives.

On macOS and Linux, the file and its directory must belong to your account and deny access to group and other users. Directory mode `700` and file mode `600` are appropriate. This setup has not been verified on physical macOS or Linux systems.

Never commit the token, token file or private client configuration to Git.

The MCP server does not read `.env`. Direct token environment configuration is intended for tests and short-lived environments. Configure exactly one token source.

### Step 4: Start the bridge

In Blender, open the 3D View sidebar, select MCP Bridge and click Start MCP Bridge.

Check the local connection:

```bash
curl http://127.0.0.1:8765/healthz
```

### Step 5: Connect your MCP client

The client starts the MCP server as a child process:

```text
node /path/to/repository/dist/stdio.js
```

Provide the absolute token-file path in the server's environment.

#### Codex

Example configuration:

```toml
[mcp_servers.blender_chatgpt]
command = "node"
args = ["C:/path/to/repository/dist/stdio.js"]
env = { BLENDER_BRIDGE_TOKEN_FILE = "C:/path/to/protected-folder/bridge-token.txt" }
startup_timeout_sec = 20
tool_timeout_sec = 120
default_tools_approval_mode = "prompt"
```

See the [Codex setup guide](docs/CODEX_SETUP.md).

#### ChatGPT

ChatGPT connects through OpenAI Secure MCP Tunnel. Availability depends on your account and workspace capabilities.

See the [ChatGPT setup guide](docs/CHATGPT_SETUP.md).

#### Other MCP clients

The server uses standard MCP over STDIO. Other clients can connect using the same process command and environment configuration.

Client-specific compatibility, particularly interactive preview support, may vary.

### Step 6: Create something

Once connected, ask your assistant:

> Inspect the current Blender scene. Create a blue cube, add a camera and lighting, and render a preview.

Keep write operations in approval mode until you are familiar with the workflow.

Start with a test scene rather than an important production project.

## Visual Feedback

Interactive `blender_show_preview` is enabled by default. It supports the scene camera, Solid, Matcap, Wireframe and Solid-Wire. Click **Share image with model** in a compatible host and send a subsequent message to ask the model about the image.

Set `BLENDER_PREVIEW_UI=off` to leave the interactive tool and its UI resource out of the catalog, then restart the MCP server and refresh client discovery. A client without MCP Apps can continue to use the other tools, including native MCP images from `blender_render_preview`.

See the [preview guide](docs/PREVIEW_UI.md) for view parameters, sharing and client compatibility.

## Security

MCP Bridge for Blender deliberately exposes a bounded set of operations rather than unrestricted access to Blender's Python API.

The bridge uses localhost networking, token authentication, input validation, resource limits and restricted file destinations.

Anyone with access to the configured MCP connection can invoke its exposed tools against the active Blender scene. The bridge does not provide per-user or per-chat isolation.

Do not expose the Blender bridge port publicly.

See the [security documentation](docs/SECURITY.md).

## Documentation

| Guide                                         | Description                                         |
| --------------------------------------------- | --------------------------------------------------- |
| [Installation](docs/INSTALL_BLENDER_ADDON.md) | Build and install the Blender add-on.               |
| [Codex](docs/CODEX_SETUP.md)                  | Configure local STDIO integration.                  |
| [ChatGPT](docs/CHATGPT_SETUP.md)              | Connect through Secure MCP Tunnel.                  |
| [Tool Reference](docs/TOOL_REFERENCE.md)      | Complete MCP tool inventory and published schemas.  |
| [Architecture](docs/ARCHITECTURE.md)          | Components, communication and design decisions.     |
| [Visual Feedback](docs/PREVIEW_UI.md)         | Interactive preview configuration and limitations. |
| [Security](docs/SECURITY.md)                  | Trust boundaries and security considerations.       |
| [Troubleshooting](docs/TROUBLESHOOTING.md)    | Diagnose common connection and runtime issues.      |

## Development

```bash
npm run lint
npm run typecheck
npm test
npm run test:integration
npm run check
```

With Blender installed:

```bash
npm run test:blender
```

When updating an existing installation, rebuild the server and repackage the add-on:

```bash
npm ci
npm run build
npm run package:addon
```

Reinstall the updated add-on when required and restart the MCP client. To remove the bridge completely (add-on, token, connector entry and files it created), follow [Uninstall and clean-up](docs/UNINSTALL.md).

Keep local credentials, generated builds, dependency directories, caches and private Blender projects out of version control.

## Acknowledgments

MCP Bridge for Blender builds upon the original work of [bakaroart/blender-chatgpt-mcp](https://github.com/bakaroart/blender-chatgpt-mcp).

We gratefully acknowledge the original author and the open-source communities behind Blender, the Model Context Protocol and the libraries that make this project possible.

Original copyright and license notices are retained.

## License

This project is distributed under the MIT License.

See [LICENSE](LICENSE) and the included third-party license notices.

---

<p align="center">
  <strong>MCP Bridge for Blender</strong><br>
  by Sixtyseven Multimedia
</p>

<p align="center">
  <em>From imagination to geometry.</em><br>
  Independent by design. Connected by choice.
</p>

H9 Rev. 2 has been tested exclusively with Blender 5.3.0
(build 02f0899d78e3). See [material workflows](docs/MATERIAL_WORKFLOWS.md)
and [H9 limitations](docs/LIMITATIONS.md).
