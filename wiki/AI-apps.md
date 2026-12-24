# AI apps

Any app that supports MCP can connect to JobRat.

## Claude, ChatGPT and others

Your JobRat needs an https address the app can reach, and [`PUBLIC_URL`](Server.md) set to it.

1. Add `https://jobs.example.com/api/mcp` to your app as a custom connector.
2. Sign in to JobRat and press Allow.

The app then shows under "Claude and other apps" in Settings, where you can remove it. It loses access after 90 days without use.

Claude Code on the same computer also works with `http://localhost:2412/api/mcp`.

### Behind Cloudflare Access or another gate

Let these through:

- `/api/mcp`
- `/oauth/register`, `/oauth/token` and `/oauth/revoke`
- `/.well-known/oauth-*`

JobRat checks the sign-in on `/api/mcp` itself.

## API keys

For scripts, and apps that can't sign in. Make one key per app or device in Settings, so you can remove one without breaking the others. You see a key once. Settings has setup to copy for Claude Code, other MCP apps and `curl`.

Keys work for MCP and the REST API, but can't make other keys. Changing your password doesn't turn them off, so revoke any you don't trust.

The MCP endpoint is `POST /api/mcp`, JSON-RPC over HTTP, with `Authorization: Bearer <key>`. Sign-in is OAuth 2.1 with PKCE and dynamic client registration. Access lasts an hour, renews itself while the app is used, and only opens the MCP address.

## Tools

| Tool | What it does |
|---|---|
| `add_job`, `add_jobs_batch` | add jobs, skipping duplicates by URL or company and title (60 days); `upsert` updates instead |
| `find_job`, `list_jobs`, `get_job` | look up jobs |
| `update_job` | change fields; a status change adds a timeline stage |
| `set_note` | replace or append to a job's notes |
| `add_stage`, `update_stage` | timeline stages with date, format, duration, link and outcome |
| `list_interviews` | everything on the Interviews page |
| `add_question`, `add_questions_batch` | interview question bank, with a duplicate check |
| `stats` | counts by status and route, and applications per day for the last 30 days |
| `list_companies`, `get_company`, `update_company` | company profiles: website, LinkedIn, industry, size, HQ, description, notes |
| `list_cvs`, `get_cv`, `update_cv` | CVs: label, target role, link, notes, and how each one is doing |
| `list_snippets`, `get_snippet`, `add_snippet`, `update_snippet` | cover-letter snippets (the Cover letters page): reusable paragraphs with tags |

## Claude skill

`skills/jobrat` teaches Claude how to log jobs without duplicates and tag them so your stats stay right. For Claude Code, run this in a clone of the repo:

```sh
ln -s "$PWD/skills/jobrat" ~/.claude/skills/jobrat
```

In Claude Desktop, upload the folder as a skill.
