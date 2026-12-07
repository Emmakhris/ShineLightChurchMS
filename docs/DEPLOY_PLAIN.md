# Running ShineLight on the church's local server without Docker (plain install)

Here you install each piece yourself: Python, PostgreSQL, the app, and Caddy as the web server.
It needs no Docker, but there are more steps, and updates and backups are more manual.
Part A is for **Ubuntu Server 24.04** (recommended). Part B is for **Windows 10/11**.

Before you start, give the server a **fixed IP address** in the router (*DHCP reservation*),
for example `192.168.1.50`. The examples below use that address.

---

## Part A: Ubuntu Server 24.04

### A1. Install the software

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip postgresql caddy git
```

### A2. Create the database

```bash
sudo -u postgres psql -c "CREATE USER shinelight WITH PASSWORD 'choose-a-strong-password';"
sudo -u postgres psql -c "CREATE DATABASE shinelight OWNER shinelight;"
```

### A3. Put the app in /opt/shinelight

```bash
sudo useradd --system --create-home --shell /bin/bash shinelight
sudo mkdir -p /opt/shinelight && sudo chown shinelight: /opt/shinelight
sudo -u shinelight git clone https://github.com/Emmakhris/ShineLightChurchMS.git /opt/shinelight
```

(Or copy the folder from your PC into `/opt/shinelight` and run
`sudo chown -R shinelight: /opt/shinelight`.)

Then, as the `shinelight` user:

```bash
sudo -iu shinelight
cd /opt/shinelight
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env
```

In `.env` set:

| Setting | What to put |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string (`openssl rand -base64 48`) |
| `DJANGO_DEBUG` | `False` |
| `DB_PASSWORD` | The password from step A2 |
| `DJANGO_ALLOWED_HOSTS` | `192.168.1.50,localhost` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://192.168.1.50` |
| `DJANGO_HTTPS` | `True` |
| `SMS_BACKEND` | `console` until you have an SMS account |

Now set up the database and the first administrator:

```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py setup_church
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser
exit
```

### A4. Run the app as a service

```bash
sudo cp /opt/shinelight/deploy/linux/shinelight.service /etc/systemd/system/
sudo cp /opt/shinelight/deploy/linux/shinelight-jobs.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now shinelight shinelight-jobs.timer
systemctl status shinelight        # should say "active (running)"
```

The app now starts by itself when the server boots, and the daily birthday and roster SMS run
at 7 AM (change the time in `/etc/systemd/system/shinelight-jobs.timer`).

### A5. Set up Caddy (the web server, with HTTPS)

Replace the contents of `/etc/caddy/Caddyfile` (`sudo nano /etc/caddy/Caddyfile`) with:

```
{
	default_sni 192.168.1.50
}
https://192.168.1.50 {
	encode gzip
	request_body {
		max_size 10MB
	}
	handle_path /media/* {
		root * /opt/shinelight/media
		file_server
	}
	handle {
		reverse_proxy 127.0.0.1:8000
	}
}
```

Then `sudo systemctl reload caddy` and open `https://192.168.1.50` from a church PC.

To stop the browser warning, copy Caddy's certificate to each office PC and trust it:
`sudo cp /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt ~/shinelight-root.crt`.
On Windows double-click it → **Install Certificate** → **Local Machine** →
**Trusted Root Certification Authorities**.

(For a quick trial over plain http instead: use `:80 {` as the address line, drop the
`default_sni` block, and set `DJANGO_HTTPS=False` and `http://192.168.1.50` in `.env`.
Switch to HTTPS before real member data goes in.)

### A6. Backups

```bash
sudo install -d -o postgres -m 700 /var/backups/shinelight
sudo crontab -u postgres -e
# add this line:
0 2 * * * sh /opt/shinelight/deploy/linux/backup.sh
```

Backups go to `/var/backups/shinelight` (last 30 kept). Copy them, and the
`/opt/shinelight/media` folder, to another disk every week. To restore:

```bash
sudo systemctl stop shinelight
sudo -u postgres dropdb shinelight && sudo -u postgres createdb -O shinelight shinelight
gunzip -c /var/backups/shinelight/shinelight-YYYYMMDD-HHMM.sql.gz | sudo -u postgres psql -q shinelight
sudo systemctl start shinelight
```

### A7. Updating

```bash
sudo -u postgres sh /opt/shinelight/deploy/linux/backup.sh
sudo -iu shinelight
cd /opt/shinelight && git pull
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py collectstatic --noinput
exit
sudo systemctl restart shinelight      # applies database changes on start
```

---

## Part B: Windows 10/11

Use a PC that stays on and is not used for other daily work. Sign in with an administrator account.

### B1. Install the software

1. [Python 3.12](https://www.python.org/downloads/windows/): tick **Add python.exe to PATH**.
2. [PostgreSQL 16](https://www.postgresql.org/download/windows/): remember the `postgres` password.
3. [Caddy for Windows](https://caddyserver.com/download): save `caddy.exe` as `C:\Caddy\caddy.exe`.
4. [NSSM](https://nssm.cc/download): copy `win64\nssm.exe` to `C:\Windows\System32`. It turns
   programs into Windows services that start at boot.

### B2. Create the database

Open **SQL Shell (psql)** from the Start menu, press Enter for the defaults, type the
`postgres` password, then:

```sql
CREATE USER shinelight WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE shinelight OWNER shinelight;
\q
```

### B3. Put the app in C:\ShineLight

Copy the project folder to `C:\ShineLight`. Open **PowerShell as Administrator**:

```powershell
cd C:\ShineLight
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
notepad .env
```

Fill in `.env` the same way as the table in step A3. Then:

```powershell
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py setup_church
.\.venv\Scripts\python manage.py collectstatic --noinput
.\.venv\Scripts\python manage.py createsuperuser
```

### B4. Run the app as a service

```powershell
nssm install ShineLight powershell.exe -ExecutionPolicy Bypass -File C:\ShineLight\deploy\windows\run-server.ps1
nssm set ShineLight AppDirectory C:\ShineLight
nssm start ShineLight
```

### B5. Set up Caddy

Create `C:\Caddy\Caddyfile` in Notepad with the same content as step A5, but change
`root * /opt/shinelight/media` to `root * C:/ShineLight/media`. Then:

```powershell
nssm install Caddy C:\Caddy\caddy.exe run --config C:\Caddy\Caddyfile
nssm set Caddy AppDirectory C:\Caddy
nssm start Caddy
New-NetFirewallRule -DisplayName "ShineLight web" -Direction Inbound -Protocol TCP -LocalPort 80,443 -Action Allow
```

Caddy keeps its certificate at
`C:\Windows\System32\config\systemprofile\AppData\Roaming\Caddy\pki\authorities\local\root.crt`.
Install it on each office PC as described in step A5.

### B6. Daily SMS and backups with Task Scheduler

Open **Task Scheduler** → **Create Basic Task** twice:

| Task | When | Program | Arguments |
|---|---|---|---|
| ShineLight daily SMS | Daily, 7:00 AM | `powershell.exe` | `-ExecutionPolicy Bypass -File C:\ShineLight\deploy\windows\daily-jobs.ps1` |
| ShineLight backup | Daily, 2:00 AM | `powershell.exe` | `-ExecutionPolicy Bypass -File C:\ShineLight\deploy\windows\backup.ps1` |

In each task's properties choose **Run whether user is logged on or not**. For the backup, first
create `%APPDATA%\postgresql\pgpass.conf` for the account the task runs as, with one line:
`localhost:5432:shinelight:shinelight:your-db-password`. Backups go to `C:\ShineLightBackups`.
Copy them and `C:\ShineLight\media` to another drive every week.

To restore: stop the ShineLight service, then in PowerShell run
`& "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -h localhost -U shinelight -d shinelight --clean C:\ShineLightBackups\shinelight-YYYYMMDD-HHMM.dump`
and start the service again.

### B7. Updating

Back up first, copy the new files over `C:\ShineLight` (keep your `.env`), then:

```powershell
cd C:\ShineLight
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python manage.py collectstatic --noinput
nssm restart ShineLight
```

---

## If something goes wrong

- **Page doesn't load:** check the services. Ubuntu: `systemctl status shinelight caddy`
  and `journalctl -u shinelight -n 50`. Windows: **Services** app, ShineLight and Caddy should be Running.
- **"Bad Request (400)":** the address you typed is missing from `DJANGO_ALLOWED_HOSTS`.
- **"CSRF verification failed":** the address is missing from `DJANGO_CSRF_TRUSTED_ORIGINS`,
  or `DJANGO_HTTPS=True` is set while you use plain http.
- **Online giving** needs a public domain and port forwarding; see the last section of
  [DEPLOY_DOCKER.md](DEPLOY_DOCKER.md#online-giving-later). In the Caddyfile, replace the
  address line with your domain and remove the `default_sni` block.
