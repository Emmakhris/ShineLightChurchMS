#!/bin/sh
# Daily database backup. Run from the project folder, e.g. with cron:
#   0 2 * * * cd /path/to/shinelight && sh deploy/docker-backup.sh
# Copy the backups folder to another disk or cloud storage as well.
set -e
mkdir -p backups
STAMP=$(date +%Y%m%d-%H%M)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "backups/shinelight-$STAMP.sql.gz"
# Keep the last 30 backups.
ls -1t backups/shinelight-*.sql.gz | tail -n +31 | xargs -r rm --
echo "Backup written: backups/shinelight-$STAMP.sql.gz"
