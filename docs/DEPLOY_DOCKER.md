# Running ShineLight on the church's local server with Docker

This is the recommended way. Docker runs four pieces that come set up together and restart
on their own after a power cut:

| Piece | What it does |
|---|---|
| `db` | PostgreSQL 16, where all church data lives |
| `web` | The ShineLight app |
| `caddy` | The web server people's browsers talk to; it also handles HTTPS |
| `scheduler` | Sends the birthday and roster SMS every morning |

Plan about one hour the first time.

---

## 1. Prepare the server machine

- Any PC or mini server that stays on: 4 GB RAM, 2 CPU cores and 50 GB disk is plenty for
  under 30 staff users. Connect it to the church router by cable.
- Install **Ubuntu Server 24.04 LTS** (free). Windows 10/11 Pro with Docker Desktop also
  works, but Docker Desktop only runs while someone is signed in, so Ubuntu is better for a server.
- In the router, give the server a **fixed IP address** (often called *DHCP reservation*),
  for example `192.168.1.50`. Everyone will type this address, so it must not change.
- Plug it into a UPS if you can, so power cuts don't damage the database.

## 2. Install Docker (Ubuntu)

Sign in to the server and run:

```bash
sudo apt update && sudo apt install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # then sign out and back in
docker --version                   # should print a version
```

## 3. Get the code onto the server

Either copy the folder from your PC (USB stick or network share) to `/opt/shinelight`, or
clone it from GitHub (GitHub asks for your username and a
[personal access token](https://github.com/settings/tokens) as the password):

```bash
sudo mkdir -p /opt/shinelight && sudo chown $USER /opt/shinelight
git clone https://github.com/Emmakhris/ShineLightChurchMS.git /opt/shinelight
cd /opt/shinelight
```

## 4. Fill in the settings file

```bash
cp .env.example .env
nano .env
```

Change these lines (leave the rest for now):

| Setting | What to put |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string. Make one with `openssl rand -base64 48` |
| `DJANGO_DEBUG` | `False` |
| `DB_PASSWORD` | A strong password you keep somewhere safe |
| `DJANGO_ALLOWED_HOSTS` | The server's IP, e.g. `192.168.1.50,localhost` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | The address people type, e.g. `https://192.168.1.50` |
| `SITE_ADDRESS` | Same as above, e.g. `https://192.168.1.50` |
| `SITE_HOST` | Just the IP, e.g. `192.168.1.50` |
| `DJANGO_HTTPS` | `True` |
| `SMS_BACKEND` | `console` until you have an SMS account (then `arkesel` or `hubtel` plus its keys) |

**HTTPS or plain http?** With the settings above, Caddy makes its own certificate so passwords
and member data are encrypted on the church network. That is what Act 843 expects, so it is
the recommended choice. The one extra step is step 7 below. If you only want to try it out
first, you can use `SITE_ADDRESS=:80`, `DJANGO_HTTPS=False` and
`DJANGO_CSRF_TRUSTED_ORIGINS=http://192.168.1.50`, and switch to HTTPS before real data goes in.

Press Ctrl+O, Enter, Ctrl+X to save and close nano.

## 5. Start it

```bash
docker compose up -d --build
docker compose ps          # all four should say "Up" (db says "healthy")
```

The first start takes a few minutes. The app creates its tables and the default roles,
funds and groups by itself.

## 6. Create the first administrator

```bash
docker compose exec web python manage.py createsuperuser
```

Then open `https://192.168.1.50` on any PC in the church, sign in, and go to
**Administration → Church settings** to set the church name, logo and SMS sender ID.

## 7. Trust the certificate on each office PC (HTTPS only)

Until you do this, browsers show a "Your connection isn't private" warning. Do it once per PC:

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./shinelight-root.crt
```

Copy `shinelight-root.crt` to each PC (USB stick or email). On Windows, double-click it →
**Install Certificate** → **Local Machine** → **Place all certificates in the following store** →
**Trusted Root Certification Authorities** → Finish. Restart the browser. (Firefox: in
`about:config` set `security.enterprise_roots.enabled` to `true`.) Phones: install the same file
under Settings → Security → Install certificate.

## 8. Backups (do not skip)

Run a backup every night at 2 AM:

```bash
crontab -e
# add this line, then save:
0 2 * * * cd /opt/shinelight && sh deploy/docker-backup.sh >> backups/backup.log 2>&1
```

Backups go to `/opt/shinelight/backups` and the last 30 are kept. **Copy them off the server**
every week (USB drive, Google Drive or another PC). A backup that lives on the same disk is lost
with the disk.

Uploaded photos and logos are in the `media` volume. To copy them out:
`docker compose cp web:/app/media ./media-backup`.

To restore a backup (this replaces everything in the database with the backup):

```bash
docker compose stop web scheduler
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
gunzip -c backups/shinelight-YYYYMMDD-HHMM.sql.gz | docker compose exec -T db sh -c 'psql -q -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose start web scheduler
```

## 9. Updating to a new version

```bash
cd /opt/shinelight
sh deploy/docker-backup.sh          # always back up first
git pull                            # or copy the new files over
docker compose up -d --build
```

Database changes are applied automatically when the app starts.

## Daily SMS

The `scheduler` service sends birthday greetings and roster reminders every day at 7 AM.
Change the time with `DAILY_JOBS_AT=06:30` in `.env`, then `docker compose up -d`. Turn each one
on or off under **Church settings**. To send now: `docker compose exec web python manage.py run_daily_jobs`.

## Online giving later

Hubtel must reach the server from the internet, so online giving needs a public domain name
(e.g. `chms.shinelight.org`), the router forwarding ports 80 and 443 to the server, and a fixed
public IP for Hubtel to whitelist. When that is ready, set `SITE_ADDRESS=chms.shinelight.org`,
`SITE_URL=https://chms.shinelight.org`, add the domain to `DJANGO_ALLOWED_HOSTS` and
`DJANGO_CSRF_TRUSTED_ORIGINS`, and run `docker compose up -d`. Caddy then gets a free trusted
certificate by itself and step 7 is no longer needed. Everything else works without internet.

## Useful commands

| To | Run |
|---|---|
| See what is running | `docker compose ps` |
| See the app's log | `docker compose logs -f web` |
| Restart everything | `docker compose restart` |
| Stop everything | `docker compose down` (data is kept) |
| Run the tests | `docker compose exec web python manage.py test tests` |

**Never run `docker compose down -v`**: the `-v` deletes the database.

## If something goes wrong

- **Page doesn't load:** `docker compose ps`. If something isn't "Up", look at
  `docker compose logs web` or `docker compose logs caddy`.
- **"Bad Request (400)":** the address you typed is missing from `DJANGO_ALLOWED_HOSTS`.
- **"CSRF verification failed" on sign-in:** the address is missing from
  `DJANGO_CSRF_TRUSTED_ORIGINS`, or you used `DJANGO_HTTPS=True` with an `http://` address.
- **Other PCs can't reach it:** check the server's IP with `ip a`, and that the firewall allows
  ports 80 and 443 (`sudo ufw allow 80,443/tcp` if ufw is on).
