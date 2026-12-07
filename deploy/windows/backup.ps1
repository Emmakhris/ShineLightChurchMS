# Daily database backup on Windows. Task Scheduler runs this every night.
# Set $PgBin to your PostgreSQL bin folder, and put the database password in
# %APPDATA%\postgresql\pgpass.conf (localhost:5432:shinelight:shinelight:YOUR-PASSWORD).
$PgBin = "C:\Program Files\PostgreSQL\16\bin"
$Dir = "C:\ShineLightBackups"
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmm"
& "$PgBin\pg_dump.exe" -h localhost -U shinelight -F c -f "$Dir\shinelight-$Stamp.dump" shinelight
# Keep the last 30 backups.
Get-ChildItem "$Dir\shinelight-*.dump" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 30 | Remove-Item
Write-Output "Backup written: $Dir\shinelight-$Stamp.dump"
