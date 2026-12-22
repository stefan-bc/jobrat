# JobRat

A small job application tracker for a few people. You get a table of applications, a side panel for each one, company profiles, interview stages and a stats page. Connect Claude, ChatGPT or another app that supports MCP, and it can work with all of it: draft a cover letter from your own snippets, prepare you for an interview with questions you've had before, or work out which CV gets replies.

If you write your CVs in [Reactive Resume](https://rxresu.me), JobRat can connect to it, [show them and link each one to the jobs you sent it to](#reactive-resume).

You run it on your own computer or server, and your data stays there. It works in a phone's browser too. Try it with made-up jobs at [demo.jobrat.app](https://demo.jobrat.app). The [wiki](wiki/README.md) covers what can go wrong, and [CHANGELOG.md](CHANGELOG.md) what is new. Found a problem? [Open an issue](https://github.com/stefan-bc/jobrat/issues/new/choose) or [write to us](https://jobrat.app/#contact).

![Jobs on a board, one column per status](docs/screenshot.webp)

![Stats page](docs/stats.webp)

![On a phone: the list, an open job and stats](docs/phone.webp)

## Run it with Docker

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

Open http://localhost:2412 and create your account. Data is stored in `./data`. Set `HOST_PORT` in `.env` to use a different port. `HOST_PORT=127.0.0.1:2412` keeps JobRat off the network, so only this machine can open it; use that behind a reverse proxy on the same machine. Docker's ports skip firewalls such as ufw. To update:

```sh
docker compose pull && docker compose up -d
```

To run it from the code instead, clone this repo and run `docker compose up -d` in it. Update that with `git pull` and `docker compose up -d --force-recreate`. The encrypted off-site copies below need this version.

## How it's built

- Server: Python's standard library and nothing else, so there are no packages to install or keep patched.
- Storage: SQLite, one database file per person.
- Front end: React, Tailwind and shadcn/ui.
- AI: an MCP server with OAuth sign-in, so Claude and other assistants can read and update your jobs.
- Sign-in: scrypt password hashes and two-step codes, or your own sign-in proxy.
- Docker: one image for PCs and ARM machines, with a read-only file system.

## Run it locally

```sh
DATA_DIR=./data PORT=2412 python3 app/server.py
```

Open http://localhost:2412 and create your account. For development, `DEV_USER=you@example.com` signs you in without a password; never set it on a server others can reach.

## Sign-in

Passwords are built in; a sign-in proxy can replace them. API keys work with both. A gate in front of the server, such as Cloudflare Access, is separate: JobRat ignores it and still asks for its own sign-in.

### Password (default)

Nothing to configure: open JobRat and create your account. The first visitor to a new server gets to do this, so do it before you make the server reachable from the internet, and use https there.

The password is optional, and each person turns their own on or off in Settings. With it off, the email alone signs in, so anyone who can open the site and knows the email gets that person's jobs: leave it on unless something else guards the server. A server with one account and no password has no sign-in page at all.

To add someone, or to let someone back in who lost their password or phone:

```sh
docker compose exec jobrat python /app/server.py no-password sam@example.com
```

That turns the password and two-step sign-in off and signs out their browsers; their jobs stay. Have them turn a password on in Settings straight away. Accounts that came from a proxy need this once too.

Two-step sign-in needs a password first (any authenticator app, with 8 recovery codes). Passwords are stored as scrypt hashes, sessions and recovery codes as SHA-256 hashes. The authenticator secret has to be readable by the server, so keep `data/` and its backups private. A browser stays signed in until 30 days pass without use. Ten wrong tries in 15 minutes block sign-in to that account from that address until the 15 minutes are up. A hundred wrong tries block the account from everywhere. Browsers already signed in carry on.

Behind a reverse proxy, every visitor seems to come from the proxy's address, so a stranger's wrong tries can block you too. Set `CLIENT_IP_HEADER=X-Real-IP` in `.env`, or whichever header your proxy puts the visitor's address in (`CF-Connecting-IP` for Cloudflare). The proxy has to overwrite any copy a visitor sends, and nobody should be able to reach JobRat without going through it.

### Sign-in proxy (Authelia, Authentik, Tailscale)

```sh
PROXY_AUTH_HEADER=Remote-Email
PROXY_AUTH_FROM=172.18.0.2
```

The header must hold an email address, and only the addresses or ranges in `PROXY_AUTH_FROM` may send it. List the proxy alone, and make sure it overwrites any copy of the header a visitor sends.

Set `PUBLIC_URL=https://jobs.example.com` in a `.env` next to `compose.yaml` when JobRat has its own address. `HOST_PORT` in the same file changes the port on the machine (2412 unless set).

Setting up a proxy turns password sign-in off. `PASSWORD_LOGIN=on` keeps it available as well, `PASSWORD_LOGIN=off` forces it off.

### Email links

With a [Resend](https://resend.com) key, the sign-in page gets a "Forgot your password?" button. Put these in `.env`:

```sh
PUBLIC_URL=https://jobs.example.com
RESEND_API_KEY=...
MAIL_FROM=JobRat <hello@example.com>
```

The address in `MAIL_FROM` must belong to a domain you verified with Resend. JobRat stops at 90 emails a day; `MAIL_DAILY_LIMIT` changes that.

### Google sign-in

Create an OAuth client of type "Web application" in the Google Cloud console, with `https://jobs.example.com/auth/google/callback` as its redirect address, and set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Unless sign-up is on, Google only lets in people who already have an account. Someone with two-step sign-in on is still asked for their code.

### Sign-up for anyone

`SIGN_UP=on` lets anyone open an account, by email link or with Google. It needs the email settings above and an https address. On such a server every account has a password or uses Google, addresses that users type can't reach the server's own network, and one account can store 200 MB (`ACCOUNT_MB`) and make 600 requests a minute. `MAX_ACCOUNTS=100` closes sign-up once there are 100 accounts, and it stays closed even if people leave, until you raise the number; people who have an account can still sign in. Set `CLIENT_IP_HEADER=CF-Connecting-IP` when all traffic comes through Cloudflare, so the limit on email links counts per visitor. `PRIVACY_URL` adds a link to your privacy policy.

Everyone can delete their account in Settings. The daily copies in `data/backups` still hold it for up to 14 days.

### Chrome extension

[JobRat for Chrome](https://github.com/stefan-bc/jobrat-chrome) saves the job ad you are looking at, from LinkedIn, Indeed, Glassdoor, most job boards or a company's own page. It can save to more than one JobRat. It has its own repo, with how to install it.

### Reactive Resume

[Reactive Resume](https://rxresu.me) is a free, open source CV builder that you can also run yourself. To connect it, open Settings, choose Reactive Resume, and enter its address and an API key from your Reactive Resume account. It's optional, and each person connects their own.

- Your CVs show up on the CVs page, where you can preview the PDF or open the CV in Reactive Resume to edit it.
- A job is linked to its CV by name: the CV "CV Support Lead" goes with the tag `cv-support-lead`. You can also pick the CV yourself on the CVs page.
- Stats count each version of a CV separately, by the date you last changed it in Reactive Resume.
- "Save snapshot" keeps a copy of the PDF as it is now, so you can still see what you sent after you change it.

On a server with several accounts, JobRat only follows Reactive Resume to another address if that address is public. If you get a message about this, enter the address people use for Reactive Resume.

If both run in Docker, `localhost` won't work as the address, because it means JobRat's own container. Use the machine's address on your network instead. If Reactive Resume is behind Cloudflare Access, add a service token in the same place.

### Claude and other apps

An app that supports MCP sign-in needs only the address `https://jobs.example.com/api/mcp`. It opens JobRat, you sign in and press Allow, and it appears under Claude and other apps in Settings, where you can remove it. JobRat follows OAuth 2.1 with PKCE and dynamic client registration. An app's access lasts an hour at a time, renews itself while the app is used, ends after 90 days without use, and opens the MCP address only.

Set `PUBLIC_URL` for this, or the app is sent to the wrong address. Claude on the web, desktop and phone needs an https address it can reach; Claude Code on the same computer also works with `http://localhost:2412/api/mcp`. Claude on the web calls your server from Anthropic's network, so a gate such as Cloudflare Access has to let `/api/mcp`, `/oauth/register`, `/oauth/token`, `/oauth/revoke` and `/.well-known/oauth-*` through. JobRat checks the sign-in on `/api/mcp` itself. API keys still work for everything else.

### Accounts

With a proxy, the proxy decides who gets in. `data/users.txt` decides which account each email lands in, one line per account:

```text
alex = alex@example.com
sam = sam@example.com, sam.work@example.com
```

Anyone let in who isn't listed gets an account named after their email. The file is read at startup.


### Copies in another place

JobRat makes a daily copy of everybody's data in `data/backups` and keeps 14 days (`BACKUP_DAYS`), on the same disk. To also keep encrypted copies elsewhere, create a private bucket with any S3-compatible storage (Cloudflare R2, Backblaze B2) and add this to `.env`:

```sh
COMPOSE_PROFILES=offsite
RESTIC_REPOSITORY=s3:https://<account>.r2.cloudflarestorage.com/<bucket>
RESTIC_PASSWORD=<a long random password>
AWS_ACCESS_KEY_ID=<the bucket's key id>
AWS_SECRET_ACCESS_KEY=<the bucket's secret>
```

Keep `RESTIC_PASSWORD` somewhere other than this server, such as a password manager: without it the copies can't be read. Copies are kept for 7 days. `docker compose logs offsite` shows each run. To get the newest copy back:

```sh
docker compose run --rm --entrypoint restic -v "$PWD/restored:/restored" offsite restore latest --target /restored
```

## API keys and MCP

Each person makes keys in Settings, one per app or device, so revoking one doesn't break the others. A key is shown once; the server stores only its hash. Settings shows ready-to-copy setup for Claude Code, a JSON block for other MCP clients, and a `curl` example for scripts, since keys work on the REST API too. A key can't make other keys. Changing your password doesn't turn keys off, so revoke any you don't trust.

The MCP endpoint is `POST /api/mcp` (JSON-RPC over HTTP, `Authorization: Bearer <key>`). If the rest of the site is behind Access, add a bypass for `/api/mcp` only, so MCP clients can reach it.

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

### Claude skill

`skills/jobrat/SKILL.md` teaches Claude how to record things so the stats stay right: dedupe first, `route-*` and `cv-*` tags, clean sources, stages and outcomes. Install it for Claude Code with `ln -s "$PWD/skills/jobrat" ~/.claude/skills/jobrat`, or upload the folder as a skill in Claude Desktop.

## Companies and logos

The company field offers your own companies first, then a built-in list of well-known ones (names and websites from [Wikidata](https://www.wikidata.org), CC0, plus some added by hand). Any other name can be typed.

Each company on a job gets a profile. The server fills in the website and description from the company's own site, and you or Claude can add the rest.

Logos are the company's own site icon, fetched directly from its site and cached in `data/logos/`. If the site refuses or only has an SVG, the server asks Google's icon service, which gets the company's web address and nothing else. If a logo is wrong, add `Company Name=example.com` to `data/domains.txt` and delete that company's file in `data/logos/`.

## Data

Everything lives in `data/`. On Linux its files belong to user 1000, the user JobRat runs as in Docker; change `RUN_AS` in `compose.yaml` to use another one.

The folder holds:

- `auth.db`: accounts, hashed keys, passwords and sessions
- `users/<id>/jobs.db`: one account's jobs, stages, questions and companies
- `backups/YYYY-MM-DD/`: a daily copy of every database, kept for 14 days
- `logos/`: cached company icons, shared by all accounts
- `users.txt`, `agencies.txt`, `domains.txt`: optional settings files

`agencies.txt` lists recruitment agencies, one per line, so their jobs count as agency applications in Stats.

## Front end

```sh
cd web && npm install && npm run build   # writes app/static
npm run dev                              # live reload; proxies /api to a server.py on :8741
```

The built files in `app/static` are committed, so the server needs no Node.

## Run it on a server

`compose.yaml` runs the app in `python:3.13-alpine` with `./app` mounted read-only. To put it on a server, copy `app/` and `compose.yaml` there and run `docker compose up -d --force-recreate`.

`DEMO=on` turns a JobRat into a public demo: no sign-in, and each visitor gets a private copy of made-up jobs that is deleted after 2 hours without use. Run it on its own, with its own data folder.

## Keyboard

`⌘K` to search everything · `⌘B` to fold the sidebar · `j`/`k` or arrows to move · `Enter` to open a job · `x` to select · `n` for a new job · `/` to search · `Esc` to close

The theme is dark. Pick Light in Settings if you prefer it.
