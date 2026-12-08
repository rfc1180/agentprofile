# agentprofile

[![CI](https://github.com/rfc1180/agentprofile/actions/workflows/ci.yml/badge.svg)](https://github.com/rfc1180/agentprofile/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

One-command profile switcher for AI coding agent and MCP configurations (`.mcp.json`, Claude Desktop, Cursor, Codex) with automatic pre-switch backups, diffs, and plaintext secret warnings.

## Problem & Solution

Developers juggle different sets of MCP servers and agent configs across client work, local experiments, and minimal low-token sessions. Editing JSON/TOML files by hand risks losing working setups or leaking tokens.

`agentprofile` snapshots your active configs into named profiles, automatically backs up live files before switching, diffs any two profiles, and warns if plaintext API keys or tokens appear in your config files.

## Installation

```bash
# Try instantly without installing (requires uv)
uvx --from git+https://github.com/rfc1180/agentprofile.git agentprofile --help

# Or install permanently
pip install git+https://github.com/rfc1180/agentprofile.git@v0.1.0
```

## Quick Start

```bash
# Save current .mcp.json, Claude Desktop, Cursor, and Codex configs as "work"
agentprofile save work

# Switch to a lighter profile (creates an automatic backup first)
agentprofile use minimal

# List saved profiles and check which one is active
agentprofile list
agentprofile current

# Compare two profiles
agentprofile diff work minimal
```

## Commands & Options

| Command / Option | Description |
| --- | --- |
| `agentprofile save <name>` | Snapshot existing managed configs into a named profile. |
| `agentprofile use <name>` | Back up current configs and apply the named profile. |
| `agentprofile list` | List all saved profiles and highlight the active one. |
| `agentprofile diff <p1> <p2>` | Show unified diffs across all config targets between two profiles. |
| `agentprofile current` | Print the active profile name and last backup metadata. |
| `--store-dir PATH` | Override profile storage directory (default: `~/.agentprofile`). |
| `--project-dir PATH` | Override directory for `.mcp.json` (default: current directory). |
| `--home-dir PATH` | Override home directory for Claude Desktop, Cursor, and Codex configs. |
| `--json` | Emit structured JSON output. |

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Related

- [mcplint](https://github.com/rfc1180/mcplint) — MCP config linter & tool token-budget auditor
- [mcpgate](https://github.com/rfc1180/mcpgate) — security firewall & policy proxy for any MCP server

## License

MIT
