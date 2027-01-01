# Private SQLite backups

Run only during an approved change window. Coordinate the nightly schedule and manual
pre-migration Jobs. Wait for active Jobs to finish and pause deploys during cutover.
Save the live CronJob and script ConfigMap privately for rollback.

1. Create `blog-backups` in RustFS at the HTTPS origin in
   [the CronJob](../k8s/cronjob-backup.yaml). Confirm the endpoint, TLS trust and
   path-style access. Leave anonymous access disabled. Set the `blog-media` bucket
   policy to [public media only](../k8s/blog-media-policy.json) and check for other
   public grants. Confirm anonymous media reads work and old backups return 403.
2. Create a dedicated RustFS user with only [the writer identity policy](../k8s/blog-backup-writer.json).
   No inherited permissions, list, read or delete. Restrict the web identity to media
   prefixes, removing any broad grants, including access to old snapshots. Rotate
   shared credentials and review secrets exposed in historical databases. Verify
   both identities' effective permissions using disposable objects. Public media
   remains anonymously readable by anyone.
3. Create the `blog-backup-s3` Secret in namespace `blog` through the secret manager
   with only `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for the writer. Keep
   values out of Git, shell history and logs. Never mount this Secret in the web app.
4. With a separate, temporary migration identity, copy the old prefix into the empty
   bucket. Use an encrypted workstation and a private empty directory. For example,
   with a configured AWS CLI profile and `AWS_ENDPOINT_URL` set to the RustFS origin,

   ```sh
   set -eu
   umask 077
   aws s3 cp s3://blog-media/db-backup/ source/ --recursive --only-show-errors
   aws s3 cp source/ s3://blog-backups/db-backup/ --recursive --only-show-errors
   aws s3 cp s3://blog-backups/db-backup/ verified/ --recursive --only-show-errors
   diff -qr source verified
   (cd source && find . -type f -print0 | sort -z | xargs -0 sha256sum) > checksums
   (cd verified && sha256sum --quiet -c ../checksums)
   ```

   Reconcile the source inventory (228 objects at planning time) and destination
   before resuming writes. Stop on any mismatch. Protect and clean up local copies
   and revoke migration access. Retain all remote originals pending separate approval.
5. Apply only the backup manifest and run one Job. The JSON policies belong in
   RustFS, not Kubernetes.

   ```sh
   kubectl apply -f k8s/cronjob-backup.yaml
   job=backup-check-$(date +%s)
   kubectl -n blog create job --from=cronjob/blog-db-backup "$job"
   kubectl -n blog wait --for=condition=complete "job/$job" --timeout=180s
   kubectl -n blog logs "job/$job"
   ```

   Confirm both new writes and anonymous 403s. Investigate any other result before
   deployment. On public access, suspend the job, block public reads immediately
   and investigate exposure. The read-only mount needs readable WAL and shared-memory
   sidecars when WAL is active. Never bypass WAL with SQLite immutable mode.
6. With a separate restore identity, download both new objects into isolation.
   Compare SHA-256 hashes, run `sqlite3 -readonly "$RESTORED_DB" 'PRAGMA integrity_check;'`
   (expect `ok`), and check recent posts in a disposable offline blog instance.
   Never overwrite the live PVC. Confirm the next scheduled Job succeeds.
7. **Rollback** by suspending the CronJob and pausing migrations. Keep both buckets
   private for backups. Restore a known-good private writer or adapt the saved job
   and script to the dedicated bucket and Secret before resuming. Never reinstate
   media credentials or raw file copying. Repeat the manual Job and restore check.

**Retention proposal.** Keep the rolling latest copy, 30 daily and 12 monthly snapshots
(about 86 MB at 2 MB each). The existing inventory is only about 456 MB. Keep it until
restore verification and explicit deletion approval. No expiration rules are installed.
