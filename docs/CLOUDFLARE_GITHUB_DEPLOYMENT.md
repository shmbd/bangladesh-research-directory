# Deploying Bangladesh Research Directory with GitHub & Cloudflare

The repository includes a turnkey **Cloudflare Workers + Static Assets + Edge REST API (`/api/v1/*`) + Optional Cloudflare D1** deployment target configured in [`wrangler.jsonc`](../wrangler.jsonc) and automated via [`.github/workflows/deploy-cloudflare.yml`](../.github/workflows/deploy-cloudflare.yml).

## Option A: Direct Deployment via Connected Antigravity Plugins (Fastest)

1. Connect the **GitHub** and **Cloudflare** plugins in chat.
2. Once connected, Antigravity will automatically:
   - Create the `bangladesh-research-directory` GitHub repository under your GitHub account and push `main`.
   - Deploy `wrangler.jsonc` (`cloudflare/src/worker.ts` + `cloudflare/public/`) directly to your Cloudflare account and return your live `https://bangladesh-research-directory.<subdomain>.workers.dev` URL.

## Option B: GitHub Actions / Cloudflare Workers Builds

1. Push `main` to GitHub:
   ```bash
   git remote add origin https://github.com/<your-username>/bangladesh-research-directory.git
   git push -u origin main
   ```
2. Either:
   - **Cloudflare Dashboard (Zero Secrets Needed)**: Go to **Cloudflare Dashboard → Compute (Workers & Pages) → Create → Import a Git repository**, select `bangladesh-research-directory`, and leave the deploy command as `npx wrangler deploy`. Every push to `main` deploys automatically!
   - **GitHub Actions**: Add `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` under **GitHub Repository Settings → Secrets and variables → Actions**. Pushing to `main` runs `.github/workflows/deploy-cloudflare.yml`.

## Optional: Attach Cloudflare D1 Serverless SQL Persistence

```bash
npx wrangler d1 create brd-edge-db
# Copy the returned database_id into wrangler.jsonc under d1_databases
npx wrangler d1 execute brd-edge-db --remote --file=cloudflare/d1_schema.sql
npx wrangler deploy
```
