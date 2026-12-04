# ChatGPT Setup

Use `docs/CODEX_SETUP.md` instead when your goal is local Codex usage with Codex/ChatGPT plan quota. This project does not require `OPENAI_API_KEY` for either path.

Use the current official OpenAI documentation for Apps SDK/MCP servers and Secure MCP Tunnel:

- https://developers.openai.com/apps-sdk/build/mcp-server
- https://developers.openai.com/apps-sdk/deploy/connect-from-chatgpt
- https://developers.openai.com/api/docs/mcp

General ChatGPT connector flow:

1. Enable the required ChatGPT developer/custom connector capability for your account or workspace.
2. Create or obtain a Secure MCP Tunnel in the OpenAI Platform.
3. Download the current tunnel client from the official source named by the docs.
4. Configure it to start this server over STDIO (build it first with `npm run build`). With the tunnel client this is the `--mcp.command` option:

   ```text
   node C:/path/to/repository/dist/stdio.js
   ```

   The server needs `BLENDER_BRIDGE_TOKEN_FILE` (absolute path of the protected token file, see [Step 3 of the README](../README.md#step-3-create-a-protected-token-file)) in its environment, which it inherits from the process that starts it. Never put the token value into a tunnel configuration. Pass the tunnel runtime key by file reference, not as a plain value, and do not start the tunnel client with unrelated API keys in its environment.

5. Run the tunnel client. Everyone who may use this tunnel or its connector can use **all** tools on the same Blender scene; the server does not separate chats or users.
6. Run its doctor or diagnostic command.
7. In ChatGPT connector settings, select the tunnel.
8. Scan and review the exposed tools.
9. Start a new conversation with the connector enabled.
10. Set connector permissions conservatively.
11. Refresh connector metadata after changing tool definitions.

This project does not hard-code product UI labels because those can change.
