# Server settings

Put settings in a file called `.env`, next to `compose.yaml`, then run `docker compose up -d`.

| Setting | Default | What it does |
|---|---|---|
| `HOST_PORT` | `2412` | The port on your machine. `127.0.0.1:2412` keeps JobRat off the network. |
| `PUBLIC_URL` | none | The address people use, such as `https://jobs.example.com`. AI apps need it to sign in. |
| `BACKUP_DAYS` | `14` | How many days of backups to keep. |

Docker's ports skip firewalls such as ufw. If your reverse proxy is on the same machine, use `HOST_PORT=127.0.0.1:2412`.

## Passwords

Each person can turn their password on or off in Settings. With it off, anyone who can open the site and knows the email gets in, so leave it on unless something else guards the server. A server with one account and no password has no sign-in page at all.

2FA is called "Two-step sign-in" in Settings and needs a password first. It works with any authenticator app and comes with 8 recovery codes.

A browser stays signed in until it goes 30 days without use.

### Add someone, or let them back in

```sh
docker compose exec jobrat python /app/server.py no-password sam@example.com
```

This turns off the password and 2FA for that account and signs out its browsers. The jobs stay. Set a new password in Settings straight away.

Accounts that came from a sign-in proxy need this once too, if you switch to passwords.

### Wrong passwords

Ten wrong tries in 15 minutes block that address from the account until the 15 minutes are up. A hundred block the account from everywhere. Browsers already signed in carry on.

Behind a reverse proxy, everyone seems to have the same address, so a stranger's wrong tries can block you too. Set `CLIENT_IP_HEADER` to the header your proxy puts the visitor's address in, such as `X-Real-IP`, or `CF-Connecting-IP` for Cloudflare. The proxy has to overwrite any copy a visitor sends, and nobody should be able to reach JobRat without going through it.

### What's stored

Passwords are scrypt hashes. Sessions, API keys and recovery codes are stored as hashes too. The server has to be able to read the 2FA secret, so keep `data/` and its backups private.

## Sign-in proxy

For Authelia, Authentik, Tailscale and similar:

```sh
PROXY_AUTH_HEADER=Remote-Email
PROXY_AUTH_FROM=172.18.0.2
```

The header must hold an email address. `PROXY_AUTH_FROM` is the address or range allowed to send it. List only the proxy, and make sure it overwrites any copy of the header a visitor sends.

This turns password sign-in off. `PASSWORD_LOGIN=on` keeps both, `PASSWORD_LOGIN=off` forces passwords off.

The proxy decides who gets in. `data/users.txt` decides which account each email opens:

```text
alex = alex@example.com
sam = sam@example.com, sam.work@example.com
```

Anyone not listed gets an account named after their email. Restart JobRat after you change the file.

Cloudflare Access or another gate in front of JobRat is separate. JobRat ignores it and still asks for its own sign-in.

## Email links

With a [Resend](https://resend.com) key, the sign-in page gets a "Forgot your password?" button.

```sh
PUBLIC_URL=https://jobs.example.com
RESEND_API_KEY=...
MAIL_FROM=JobRat <hello@example.com>
```

Use a domain you verified with Resend. JobRat stops at 90 emails a day. Change that with `MAIL_DAILY_LIMIT`.

## Google sign-in

Create an OAuth client of type "Web application" in the Google Cloud console. Its redirect address is `https://jobs.example.com/auth/google/callback`. Then set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

Google only lets in people who already have an account, unless sign-up is on. Anyone with 2FA is still asked for their code.

## Open sign-up

`SIGN_UP=on` lets anyone create an account, by email link or with Google. It needs https and the email settings above.

| Setting | Default | What it does |
|---|---|---|
| `MAX_ACCOUNTS` | no limit | Closes sign-up at this many accounts. It stays closed if people leave, until you raise the number. Existing accounts still work. |
| `ACCOUNT_MB` | `200` | Storage for each account, in MB. |
| `PRIVACY_URL` | none | Adds a link to your privacy policy. |

With sign-up on, every account has a password or uses Google, can make 600 requests a minute, and can't use an address it types in to reach the server's own network. If all traffic comes through Cloudflare, set `CLIENT_IP_HEADER=CF-Connecting-IP` so the limit on email links counts per visitor.

Anyone can delete their account in Settings. Daily backups still hold it for up to 14 days.

## Backups

JobRat copies everyone's data to `data/backups` every day, on the same disk.

For encrypted copies somewhere else, run JobRat [from the code](#run-from-the-code), create a private bucket with any S3-compatible storage, such as Cloudflare R2 or Backblaze B2, and add this to `.env`:

```sh
COMPOSE_PROFILES=offsite
RESTIC_REPOSITORY=s3:https://<account>.r2.cloudflarestorage.com/<bucket>
RESTIC_PASSWORD=<a long random password>
AWS_ACCESS_KEY_ID=<the bucket's key id>
AWS_SECRET_ACCESS_KEY=<the bucket's secret>
```

**Keep `RESTIC_PASSWORD` somewhere other than this server.** You can't read the copies without it.

Off-site copies are kept for 7 days. `docker compose logs offsite` shows each run. To get the newest one back:

```sh
docker compose run --rm --entrypoint restic -v "$PWD/restored:/restored" offsite restore latest --target /restored
```

Then follow [Restoring a backup](What-can-go-wrong.md#restoring-a-backup).

## Reactive Resume

Each person connects their own, in Settings.

- If it's behind Cloudflare Access, add a service token in the same place.
- On a server with several accounts, JobRat only follows Reactive Resume to another address if that address is public. If you get a message about this, enter the address people use for Reactive Resume.

## Logos

JobRat gets a company's logo and description from its own website. If there's no usable logo there, it asks Google's icon service, which gets the company's web address and nothing else.

Wrong logo? Add `Company Name=example.com` to `data/domains.txt` and delete that company's file in `data/logos/`.

## The data folder

- `auth.db`: accounts, sessions, hashed passwords and keys
- `users/<id>/jobs.db`: one person's jobs, stages, questions and companies
- `backups/YYYY-MM-DD/`: daily copies
- `logos/`: company logos, shared by all accounts
- `users.txt`, `domains.txt`: described above
- `agencies.txt`: recruitment agencies, one per line, so Stats counts their jobs as agency applications

On Linux the files belong to user 1000. To use another one, set `RUN_AS=1001:1001` in `.env`, or in `compose.yaml` if you run from the code.

## Run from the code

Clone the repo and run `docker compose up -d` in it. To update:

```sh
git pull && docker compose up -d --force-recreate
```

## Public demo

`DEMO=on` turns off sign-in and gives each visitor a private copy of made-up jobs, deleted after 2 hours without use. Run it on its own, with its own data folder.
