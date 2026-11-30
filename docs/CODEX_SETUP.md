# Codex Setup

Use this path when you want Blender tools inside Codex using your Codex/ChatGPT plan quota instead of OpenAI Platform API billing.

## Authentication

Sign in to Codex with ChatGPT. Do not configure an OpenAI API key for this project.

The only required secret is `BLENDER_BRIDGE_TOKEN`, generated in Blender Preferences by the add-on. It authenticates the local MCP server to the local Blender bridge. Store it in a protected token file as described in [Step 3 of the README](../README.md#step-3-create-a-protected-token-file). The MCP server does not read `.env`.

## Transport

The MCP server uses STDIO only. It opens no network port. Codex starts it as a child process. Build it first:

```bash
npm run build
```

## Codex Configuration

For the CLI and IDE extension, the configuration is typically `~/.codex/config.toml`, or `.codex/config.toml` inside a trusted project. Use absolute paths, and pass only the **path** of the token file, never the token value:

```toml
[mcp_servers.blender_chatgpt]
command = "node"
args = ["C:/path/to/repository/dist/stdio.js"]
env = { BLENDER_BRIDGE_TOKEN_FILE = "C:/path/to/protected-folder/bridge-token.txt" }
startup_timeout_sec = 20
tool_timeout_sec = 120
default_tools_approval_mode = "prompt"
```

Use `/mcp` in the Codex TUI to check whether the server is active. Keep mutating tools in prompt or approval mode until you are comfortable with the workflow. If Codex runs the server under a separate sandbox account, that account cannot read your restricted token file; this combination has not been verified.

## Readiness Checks

```bash
curl http://127.0.0.1:8765/healthz
```

Then call `blender_get_status` from Codex. `BRIDGE_UNAVAILABLE` means Blender is not open or the add-on bridge is not running; `AUTH_INVALID` means the token does not match.
