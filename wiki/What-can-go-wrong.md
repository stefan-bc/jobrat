# What can go wrong

## Connecting the Chrome extension

### "That address did not answer like JobRat"

The address opens something, but it doesn't have JobRat's sign-in for apps. JobRat may be an older version. Update the server and restart it, then press Connect again. Check the port as well, since another program may be using it.

### It keeps asking you to sign in again

Cloudflare Access, or something like it, sits in front of your JobRat and its sign-in ran out. Press Sign in and the extension opens that page in a tab. How long a sign-in lasts is set in Cloudflare, under the application's session duration.

### "The tab was closed before you signed in"

The extension waits on the tab it opened. Leave it open until it closes by itself.

### A field is empty or wrong

The job site changed its page, or the ad doesn't give that detail. Type it in before you save.

## Signing in

### Someone else created the first account

The first visitor to a new server creates its account. Do it yourself before the server can be reached from the internet.

### A password is off and the site is open

With the password off, an email address is enough to sign in. A server with one account and no password has no sign-in page at all. Only turn it off when something else, such as Cloudflare Access, decides who can reach the site. The home address doesn't go through Cloudflare, so anyone on the home network can still get in that way.

### "Too many tries"

Ten wrong tries in 15 minutes block sign-in to that account from that address. The message says how long is left. If it was someone else and JobRat is behind a reverse proxy, set `CLIENT_IP_HEADER` as [Server settings](Server.md#wrong-passwords) describes, so that their tries don't count as yours.

### A lost password or authenticator

Run this on the server. It turns off the password and two-step sign-in for that person and keeps their jobs. They should set a new password straight away.

```sh
docker compose exec jobrat python /app/server.py no-password sam@example.com
```

### "Sign-up is closed"

The server has as many accounts as `MAX_ACCOUNTS` allows, or more, so nobody new can sign up. People who already have an account can still sign in and reset their password. Older versions say "Account limit reached".

Deleting accounts doesn't open sign-up again. Raise the number above the count of accounts and restart the server.

Don't close sign-up on a public server with `SIGN_UP=off`. That setting also turns off the storage limit and the block on private network addresses.

## Data

### "Permission denied" when you open files in `data/`

This happens on Linux. JobRat runs as user 1000 and gives itself the files in `data/` each time it starts. If your own user has another number (`id -u` shows it), put that number in `RUN_AS` in `compose.yaml`, for example `RUN_AS=1001:1001`, and run `docker compose up -d`.

If the log says "can't hand /data to user 1000", the disk doesn't allow a change of owner, which is common with network shares. JobRat still works, but it keeps running as root.

### The server's disk fails

JobRat copies every database once a day and keeps 14 days, but the copies are in `data/backups/` on the same disk as the originals. Copy `data/` to another machine as well. It holds the hashed passwords and the authenticator secrets, so keep that copy private.

JobRat can also send an encrypted copy to online storage every day; [Server settings](Server.md#backups) has the details. If the storage is a Cloudflare R2 bucket limited to the EU, use the address with `.eu.` in it, because the default one doesn't find the bucket. Just after you turn R2 on, both addresses can refuse connections for a minute.

### Restoring a backup

To put one person's records back, use Settings, Restore my data, with the JSON file from Download my data. It adds what is missing and leaves everything else alone. Saved CV PDFs, API keys and settings aren't in that file.

The steps below bring back a whole server. Each daily backup holds `auth.db`, one `<account>.db` per account, and `<account>_files/cv_snapshots/` if that account saved CV PDFs.

Stop JobRat first and move the current `data/` aside so you can go back if something goes wrong:

```sh
docker compose down
mv data data.before-restore
```

If you are restoring from an off-site restic copy, pull the latest snapshot into a temporary folder first (using the `RESTIC_*` and `AWS_*` values from `.env`):

```sh
restic restore latest --target /tmp/jobrat-restore
```

Then point `BACKUP` at the dated folder (`data.before-restore/backups/YYYY-MM-DD` for a local copy, or the `YYYY-MM-DD` folder inside `/tmp/jobrat-restore`) and rebuild `data/`:

```sh
mkdir -p data/users
cp "$BACKUP/auth.db" data/auth.db
for db in "$BACKUP"/*.db; do
  acct=$(basename "$db" .db)
  [ "$acct" = auth ] && continue
  mkdir -p "data/users/$acct"
  cp "$db" "data/users/$acct/jobs.db"
  [ -d "$BACKUP/${acct}_files/cv_snapshots" ] && cp -R "$BACKUP/${acct}_files/cv_snapshots" "data/users/$acct/cv_snapshots"
done
for f in users.txt domains.txt agencies.txt; do
  [ -f "data.before-restore/$f" ] && cp "data.before-restore/$f" "data/$f"
done
```

On a server where JobRat runs as user 1000 from the start, set ownership so the container user can write to the restored files:

```sh
chown -R 1000:1000 data
```

Never copy a backup over an existing `data/` folder without clearing old `-wal` and `-shm` files beside `auth.db` and `jobs.db`; starting into a fresh `data/` avoids that.

Start JobRat again, sign in, and check your jobs, cover letter snippets and CV PDFs:

```sh
docker compose up -d
```

Accounts deleted and API keys or connected apps removed since the backup date come back with the restored databases, so remove them again once the server is up.

### Claude can't connect, but the website works

Cloudflare Access is probably stopping it. `/api/mcp` needs its own Access application with a Bypass policy. JobRat still asks for a key there.

That is enough for a key. When Claude signs in without one, it also needs `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource`, `/oauth/register`, `/oauth/token` and `/oauth/revoke` to get past Cloudflare. Leave `/oauth/authorize` behind Access, because that is the page a person opens.

## Off-site backups

### "Access Denied" in the off-site log

The storage key works but isn't allowed to open that bucket. In Cloudflare, open R2, API Tokens, edit the key and add the bucket. Then restart the off-site container.

## Logos and icons

### A company has the wrong logo

JobRat had to guess the company's website and found someone else's. Open the company and fill in its website. The old logo is dropped and a new one is fetched from that site. Reload the page after a minute.

### The old icon still shows after an update

Browsers keep a site's tab icon for a long time, separately from the page. The server can already send the new one while your tab still shows the old one. Reload the page, or close the tab and open the site again.
