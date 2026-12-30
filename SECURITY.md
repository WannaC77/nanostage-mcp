# Security Policy

`nanostage-mcp` is a **local stdio MCP server** intended to run under the user's own OS account.

## Important Security Notes

- The `bl_run` tool executes caller-supplied Python code inside headless Blender (`blender -b`). **Do not expose this server over an unauthenticated network endpoint** or pass untrusted scripts into `bl_run`.
- No telemetry, credentials, or user data are transmitted externally.

## Reporting Issues

Please open a private security advisory on GitHub (<https://github.com/WannaC77/nanostage-mcp/security/advisories>).
