# Copy a snapshot offsite

On the Linux backup host, install rclone and configure an existing S3, B2 or R2 remote
with access to the backup prefix. Keep its credentials on the host. Keep the portal
encryption key in a separate password manager.

After a backup completes, pass the exact archive path and the destination to the copy command.
For example, with a remote named archive and a bucket named kit-backups, run

```sh
./scripts/copy-backup-offsite.sh /backups/portal-20261203-110000.db.gz archive:kit-backups/portal
```

The command tests local gzip integrity, copies the archive, reads it back and compares
SHA-256 digests. Budget for a download of the compressed archive per verification.
An existing object with different contents causes failure. Retries accept identical copies.
Retention on the remote is controlled independently by the owner. Configure an appropriate
bucket lifecycle and run periodic restores into an empty disposable database.
