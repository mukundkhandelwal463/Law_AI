# BharatLaw AI — Backup, Restore & DPDP Launch Runbook

## 1. Automated Portable Backup & Restore Verification

BharatLaw AI includes checksum-verified backup/restore commands inside `backend/app/cli.py`:

```powershell
# Create SHA-256 verified backup of database tables and ObjectStorage objects
.\.venv\Scripts\python.exe -m app.cli backup-create --output-dir ..\backups\drill-01

# Verify every table JSON and object file checksum against backup_manifest.json
.\.venv\Scripts\python.exe -m app.cli backup-restore --bundle-dir ..\backups\drill-01 --verify-only

# Restore a verified bundle to a target environment
.\.venv\Scripts\python.exe -m app.cli backup-restore --bundle-dir ..\backups\drill-01
```

## 2. Production Docker (PostgreSQL + MinIO + Qdrant) Backup Drill

When operating the Docker Compose stack (`infra/docker/docker-compose.yml`):

1. **PostgreSQL logical dump**:
   ```bash
   docker compose -f infra/docker/docker-compose.yml exec -T postgres \
     pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom > pg_bharatlaw.dump
   ```
2. **MinIO S3 bucket mirror (with client-side GPG/Age encryption before off-site copy)**:
   ```bash
   mc mirror local/"$S3_BUCKET" ./s3_backup/
   ```
3. **Verify restore into an isolated staging DB** before rotating production credentials:
   ```bash
   pg_restore -U "$POSTGRES_USER" -d bharatlaw_restore_test --clean --if-exists pg_bharatlaw.dump
   ```

## 3. DPDP Act 2023 User Rights Verification

- **Inventory & Notice Timestamp**: `GET /api/v1/auth/me/privacy-summary`
- **Data Portability Export**: `GET /api/v1/auth/me/export` (`Cache-Control: no-store`, excludes `password_hash` and `mfa_secret`)
- **Right to Erasure**: `DELETE /api/v1/auth/me` (requires password re-authentication + `"ERASE MY DATA"`, deletes all DB workspaces, documents, reports, chats, sessions, and `ObjectStorage` files, and records only an anonymized SHA-256 digest audit log).

## 4. Fictional Staging Demo Data

To populate non-production staging instances with clearly fictional corpus and case records:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m app.cli seed-demo
```

`seed-demo` automatically refuses to execute when `APP_ENV=production`.
