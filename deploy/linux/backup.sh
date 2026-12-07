#!/bin/sh
# Daily database backup for a plain install on Linux. Schedule as the postgres user, e.g.
#   sudo crontab -u postgres -e   and add:   0 2 * * * sh /opt/shinelight/deploy/linux/backup.sh
# Copy the backup folder to another disk or cloud storage as well.
set -e
DIR=${BACKUP_DIR:-/var/backups/shinelight}
mkdir -p "$DIR"
STAMP=$(date +%Y%m%d-%H%M)
pg_dump shinelight | gzip > "$DIR/shinelight-$STAMP.sql.gz"
# Keep the last 30 backups.
ls -1t "$DIR"/shinelight-*.sql.gz | tail -n +31 | xargs -r rm --
echo "Backup written: $DIR/shinelight-$STAMP.sql.gz"
