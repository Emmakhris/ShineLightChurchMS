# Starts the app on Windows (plain install). NSSM runs this as a service; see docs/DEPLOY_PLAIN.md.
Set-Location $PSScriptRoot\..\..
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\waitress-serve.exe --listen=127.0.0.1:8000 --threads=8 --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto config.wsgi:application
