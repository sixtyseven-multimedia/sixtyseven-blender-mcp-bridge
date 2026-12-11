# Q-B connector Discovery

Run this check only once the owner has authorized the operating
environment. The local H9 acceptance does not use a production connector.

1. Select the authorized connector's Streamable HTTP MCP endpoint with
   the widget enabled. Use its standard authorized bearer credential
   via the optional `H9_DISCOVERY_BEARER` environment variable.
2. Run `node scripts/check-h9-discovery.mjs <authorized MCP endpoint>`
   and retain its JSON stdout with the connector build and time.
3. Check that the output contains 62 distinct H9 tool names and an input
   schema for every entry. The script reads paged `tools/list` responses
   and verifies the names against the maintained STDIO reference. It
   uses the returned schema as each tool's availability evidence and
   does not invoke tool handlers.
