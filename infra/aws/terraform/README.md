# BharatLaw AI — AWS Mumbai (`ap-south-1`) Terraform Deployment

Provisions **one EC2 instance** (Ubuntu 24.04 LTS, encrypted `gp3` volume, IMDSv2 enforced, Elastic IP, 2 GB swap) running the single-origin container (`infra/docker/Dockerfile.online`) connected to your **external Neon PostgreSQL 16** database. When `public_domain` is set, **Caddy** is automatically installed for free Let's Encrypt HTTPS (`COOKIE_SECURE=true`).

> **Security:** `terraform.tfvars` and `*.tfstate*` are **gitignored** — never commit them. Rotate any DB password pasted in chat before running `terraform apply`.

## Prerequisites
1. **AWS Free Plan account** (set up **AWS Budgets** first; card/₹2 UPI hold required in India).
2. **IAM Access Keys** (or run inside **AWS CloudShell** where credentials are pre-configured!).
3. **Terraform >= 1.6** installed (in CloudShell or locally via `winget install Hashicorp.Terraform`).
4. **Rotated Neon direct `postgresql://...` URL** (Pooling **OFF**).

## Quick Deploy Steps (5 Minutes)
```bash
cd infra/aws/terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars and set database_url to your ROTATED Neon URL.

terraform init
terraform plan
terraform apply
```
Wait ~4–6 minutes after `terraform apply` for Docker to build `Dockerfile.online` on the EC2 instance (check progress via **EC2 Instance Connect**: `sudo tail -f /var/log/bharatlaw-bootstrap.log`).

Then verify the printed outputs:
- `health_url` → `{"status":"ok", ...}`
- `website_url` → `/website`
- `offline_hub_url` → `/offline`
- `assistant_url` → `/assistant`

## Clean Teardown (Stops All Credit Burn)
```bash
terraform destroy
```
*(Note: your Neon database and all data inside Neon are untouched when destroying EC2.)*
