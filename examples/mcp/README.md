# Sanitized Alien MCP trace

Do not create this file until real hackathon access is available. First call the standard MCP
handshake and `tools/list`, then record the real tool names and safe schemas. A minimal sanitized
trace accepted by the adapter has this shape:

```json
{
  "schema_version": "1.0",
  "server": "public server label, not a secret URL",
  "tools": [
    {"name": "the_real_name_from_tools_list", "inputSchema": {}}
  ],
  "calls": [
    {
      "tool": "the_real_name_from_tools_list",
      "arguments": {"safe": "non-secret arguments only"},
      "returned_record_ids": ["an_exact_openaire_id"],
      "latency_ms": 123,
      "error": null
    }
  ]
}
```

Never include tokens, authorization headers, private gateway URLs, cookies, personal data or
unredacted private prompts. Build with:

```bash
openaire-ledger build --mcp-trace path/to/sanitized-trace.json
```

The adapter fails if a call names a tool absent from `tools`, and lists candidate ids not present in
the direct Graph fixture as rejected rather than promoting them to evidence. The generated pack
does not preserve raw argument strings, unverified returned ids or error messages: only allowlisted
non-sensitive values, redaction/rejection counts, verified public Graph ids, finite non-negative
latency and an error-present boolean are retained.
