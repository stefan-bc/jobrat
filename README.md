# JobRat

Self-hosted job application tracker. It helps you organise your job search and makes it less boring. Works with Claude, ChatGPT and any other AI app that supports MCP.

[Demo](https://demo.jobrat.app) · [Website](https://jobrat.app) · [Help](https://jobrat.app/help) · [Chrome extension](https://chromewebstore.google.com/detail/lmopikabhafjkdjpokphbjdggdafmdmk)

![Jobs on a board, one column per status](docs/screenshot.webp)

![Stats page](docs/stats.webp)

![On a phone: the list, an open job and stats](docs/phone.webp)

## Features

- See all your applications in a list or on a board.
- Keep the full job ad, even after the company takes it down.
- Save ads from most job boards with the [Chrome extension](https://github.com/stefan-bc/jobrat-chrome).
- Find out which CV and which job board get you replies.
- Keep interview dates, notes and the questions you were asked.
- Reuse your best cover letter paragraphs.
- Search everything with `⌘K`. There are [more shortcuts](wiki/README.md#keyboard).
- Use it on your phone, in the browser.
- Import a CSV, and download your data whenever you want.

## Install

You need [Docker](https://www.docker.com/products/docker-desktop/).

```sh
mkdir jobrat && cd jobrat
curl -O https://raw.githubusercontent.com/stefan-bc/jobrat/main/docker/compose.yaml
docker compose up -d
```

<details>
<summary>Or copy compose.yaml</summary>

```yaml
# JobRat from the ready-made image. Your data is in ./data next to this file.
services:
  jobrat:
    image: ghcr.io/stefan-bc/jobrat:latest
    container_name: jobrat
    ports:
      - "${HOST_PORT:-2412}:2412"  # HOST_PORT in .env: the port on this machine
    # JobRat starts as root only to give ./data to user 1000, then carries on as that user with no special rights.
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    cap_add: [CHOWN, DAC_OVERRIDE, SETUID, SETGID]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 1g
    pids_limit: 300
    env_file:  # settings such as PUBLIC_URL; see the README
      - path: .env
        required: false
    volumes:
      - ./data:/data
    restart: unless-stopped
```

</details>

Open http://localhost:2412 and create your account. Your data is in the `data` folder, next to `compose.yaml`.

To update:

```sh
docker compose pull && docker compose up -d
```

## AI apps

> Claude, find me 10 jobs, apply and log them in JobRat.

JobRat doesn't apply for you, but an AI app with web access can help with that and log everything here. It can also:

- write a cover letter from your own snippets
- get you ready for an interview with questions you've had before
- tell you which CV gets interviews, and for what kind of job

To connect Claude Code on the same computer, run this, then type `/mcp` in Claude Code to sign in:

```sh
claude mcp add --transport http --scope user jobrat http://localhost:2412/api/mcp
```

For Claude on the web, ChatGPT and others, see [AI apps](wiki/AI-apps.md). You don't need AI to use JobRat.

## Reactive Resume

If you make your CVs in [Reactive Resume](https://rxresu.me), connect it in Settings with its address and an API key.

- Preview your CVs in JobRat, or open them in Reactive Resume to edit.
- Jobs link to CVs by tag. The CV "CV Support Lead" goes with `cv-support-lead`, or you can pick one yourself.
- Stats count each version of a CV separately.
- "Save snapshot" keeps the PDF you sent, even if you change the CV later.

If both run in Docker, use your machine's network address instead of `localhost`. [More on connecting](wiki/Server.md#reactive-resume)

## Sign-in

Email and password, with 2FA if you want it. Several people can use one JobRat, each with their own account.

**The first person to open a new JobRat creates its account, so do that before you put it online.** Use https there.

Google sign-in, email links, Authelia, Authentik, Tailscale, off-site backups and all other options are in [Server settings](wiki/Server.md).

## Development

The server is plain Python with no packages to install. Data is in SQLite, one file per person. The front end is React, Tailwind and shadcn/ui.

```sh
DATA_DIR=./data PORT=2412 python3 app/server.py
```

To work on the front end:

```sh
cd web && npm install
npm run dev     # live reload, expects server.py on port 8741
npm run build   # writes app/static, which is committed
```

`DEV_USER=you@example.com` signs you in without a password. Never set it on a server others can reach.

## Help

Something broken? Check [What can go wrong](wiki/What-can-go-wrong.md), [open an issue](https://github.com/stefan-bc/jobrat/issues/new/choose) or [send a message](https://jobrat.app/#contact). New versions are in the [changelog](CHANGELOG.md).

Company names come from [Wikidata](https://www.wikidata.org) (CC0), plus some added by hand. JobRat is [AGPL](LICENSE).
