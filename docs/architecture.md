# Architecture and trust boundaries

## Design goal

The tool should make it harder to mistake a fluent synthesis for a sourced fact. It deliberately
separates candidate discovery, Graph retrieval, deterministic normalization, optional model text
and human release.

```text
Untrusted / advisory                         Source-bound / deterministic
──────────────────────────────────────────────────────────────────────────
Research question
      │
      ├── Alien MCP candidate ids ──────────┐
      │    (optional, real trace only)       │ cross-check id
      │                                     ▼
      └── OpenAIRE Graph v3 search ──► direct entity hydration
                                             │
                                             ▼
                                      normalized record
                                             │
                         ┌───────────────────┴──────────────────┐
                         ▼                                      ▼
                  evidence claims                       missingness rules
             (pointer, URL, timestamp, hash)       (no quality inference)
                         └───────────────────┬──────────────────┘
                                             ▼
                                     human decision gate
                                             │
                                             ▼
                                 draft or released evidence pack
```

## Trust rules

1. `graph_fact` can be created only by the deterministic Graph normalizer.
2. Each non-empty fact contains a record id, JSON pointer, API URL, retrieval time and hash.
3. Empty source fields do not create claims and appear in `missing_required` when configured.
4. An MCP id becomes verified only when the same id exists in the direct Graph snapshot.
5. Human decisions live in a separate file and cannot change the source value.
6. A report stays `draft` while any shortlisted record is pending.
7. Logs and sample traces must not contain secrets or private gateway endpoints.

## Failure behavior

- HTTP 429 and transient server failures are retried with a bounded backoff.
- An invalid JSON shape, missing record id or exhausted request fails the snapshot visibly.
- An MCP call to a tool not present in the captured `tools/list` fails the build.
- Human decisions referencing ids absent from the snapshot fail the build.
- Validation rejects claims whose source is not the official OpenAIRE API.

The tool does not silently replace a failed live retrieval with cached data. Offline reproducibility
is an explicit separate command using the checked-in fixture.
