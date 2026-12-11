# Deploying the SCRC Impact Intelligence Platform

The platform runs on one Linux server with Docker Compose:

```text
browser ──HTTPS──> caddy ──> frontend (nginx: the app, and /api → backend) ──> backend ──> SQL Server
```

Caddy gets and renews the HTTPS certificate automatically. Only Caddy is reachable from
outside; the backend is reachable only through the frontend's `/api` proxy.

## 1. Get these ready first

| What | From whom | Why |
|---|---|---|
| A Linux VM (2 vCPU, 4 GB RAM, 30 GB disk) with a DNS name, e.g. `scrc-impact.uci.edu` | OIT | Ports 80 and 443 open **to the internet** (Caddy's automatic certificate needs it; otherwise see "Campus-only server" below); outbound access to PubMed, Google, the SMTP relay and SQL Server |
| An empty SQL Server database `scrc_impact` and a login for it | Campus DBAs | The login needs `db_datareader`, `db_datawriter` and `db_ddladmin` (the backend creates its tables on first start) |
| SMTP relay authorization for the server | OIT | `mta.service.uci.edu` only accepts mail from authorized UCI hosts |
| A shared SCRC Google account | SCRC | Owns the verification forms. A personal account takes the forms with it when the person leaves |
| A Google Cloud project **owned by SCRC** (not a student), with the Google Forms API enabled. It holds both OAuth clients below and the Desktop client used for the Forms token | SCRC | Whoever owns the project controls sign-in and form creation. If it was made during development, add an SCRC Owner under IAM & Admin, or create a new project; switching only means changing `GOOGLE_CLIENT_ID` in `.env` and making a new Forms token |
| Google OAuth consent screen set to **Internal** (or **In production**) | Google Cloud project owner | In *Testing*, Google expires the Forms token after 7 days |
| A **Web application** OAuth client with Authorized JavaScript origin `https://<host>` | Google Cloud project owner | Sign in with Google |

## 2. Install Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"    # then log out and back in
```

## 3. Configure

```bash
git clone <repository-url> scrc-impact-platform
cd scrc-impact-platform/deploy
cp .env.example .env               # fill in every value; the comments explain each one
mkdir secrets
```

On the campus server, set `SMTP_ENABLE_SEND=true` once OIT has authorized the relay.

In `DATABASE_URL`, URL-encode special characters in the password (`@` → `%40`, `:` → `%3A`,
`$` → `%24`, `/` → `%2F`, `#` → `%23`).
The SQL Server driver checks the server's TLS certificate. Ask the DBAs whether it is
issued by a public certificate authority; if it isn't (an internal UCI one, or
self-signed), add `&TrustServerCertificate=yes` to the end of `DATABASE_URL`.

The Google Forms token is created on a laptop, because the sign-in opens a browser.
Sign in as the shared SCRC Google account, then copy the token to the server:

```bash
cd backend
python -m app.google_auth          # see backend/README.md, "Google Forms OAuth Setup"
scp .secrets/google_token.json <server>:scrc-impact-platform/deploy/secrets/
```

## 4. Start

```bash
cd deploy
docker compose up -d --build
curl https://<host>/api/health/db                                  # {"status":"ok"}
docker compose exec backend python -m app.admin_cli add someone@uci.edu   # the first admin
```

Then sign in at `https://<host>`, add the other admins on the Settings page, and add departments, resources and researchers. Once
the researchers are in, run the first PubMed search, going back three years:

```bash
docker compose exec backend python -m app.cli --months 36
```

**Campus-only server:** if ports 80 and 443 can't be open to the internet, Caddy can't
get a certificate on its own. Ask OIT for a certificate and key for the host name,
put them in `deploy/certs/` as `cert.pem` and `key.pem`, then add a `tls` line to the
`Caddyfile` and mount the folder in `compose.yaml`:

```text
# Caddyfile                                # compose.yaml, under caddy: volumes:
{$SITE_ADDRESS} {                          - ./certs:/certs:ro
	tls /certs/cert.pem /certs/key.pem
	reverse_proxy frontend:8080
}
```

## 5. Scheduled jobs

Two commands pull in form responses and new publications. Run them from cron
(`crontab -e` on the server):

```text
0 * * * *  cd /home/<user>/scrc-impact-platform/deploy && docker compose exec -T backend python -m app.sync_forms_cli
0 6 * * *  cd /home/<user>/scrc-impact-platform/deploy && docker compose exec -T backend python -m app.cli
```

The first syncs form responses every hour; the second searches PubMed every morning.
Staff can also click **Sync responses now** on the Verification Forms page.

## 6. Operating it

- **Logs:** `docker compose logs -f backend`
- **Update:** `git pull && docker compose up -d --build`
- **Admins:** on the Settings page, or `docker compose exec backend python -m app.admin_cli add|remove|list <email>`
- **Backups:** the campus SQL Server's backups cover the data. Also keep a copy of
  `deploy/.env` and `deploy/secrets/`, which are not in Git.
- **Schema changes:** there are no migrations. The backend creates missing tables on
  start but never changes existing ones, so a release that changes a model needs a
  manual `ALTER TABLE` first.

---

## Stakeholder demo on AWS

The same stack on one EC2 instance, with SQL Server in a container
(`compose.mssql.yaml`) instead of the campus server.

- **Instance:** `m7i-flex.large` (8 GB RAM; SQL Server needs at least 2 GB), Ubuntu
  24.04, 30 GB disk, an Elastic IP. Security group: SSH from the administrator's IP;
  80 and 443 from anywhere.
- **`.env`:** `SITE_ADDRESS=<elastic-ip-with-dashes>.sslip.io` (a free name that points
  at the IP, so Caddy can get a real certificate), and the three container-database
  lines from `.env.example` instead of the campus `DATABASE_URL`.
- **Google:** add `https://<that sslip.io name>` to the Web client's JavaScript origins.
- **Email:** the UCI relay is not reachable from AWS, so keep `SMTP_ENABLE_SEND=false`.
  After creating a form, click **Copy draft**, send it from your own email, then click
  **I emailed it myself**.
- **Backup** (the container's data is lost if the instance is terminated):

  ```bash
  docker compose exec mssql bash -c "/opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P \"\$MSSQL_SA_PASSWORD\" -Q \"BACKUP DATABASE scrc_impact TO DISK = '/tmp/scrc.bak'\""
  docker compose cp mssql:/tmp/scrc.bak .
  ```

- **When the review is over:** terminate the instance and release the Elastic IP.
  A stopped instance still costs money for its disk and IP address.
