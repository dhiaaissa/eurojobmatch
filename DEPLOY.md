# Deploying the autopilot to a small server

Goal: EuroJobMatch runs 24/7, prepares applications every morning, and pings you on Telegram.
Cost: a ~€4–6/month VPS (e.g. Hetzner CX22, 2 vCPU / 4 GB) + Claude API usage.

## 1. One-time accounts / keys

| What | Where | Goes into `backend/.env` |
|---|---|---|
| Claude API key | console.anthropic.com → API keys | `ANTHROPIC_API_KEY` |
| Telegram bot | Telegram → **@BotFather** → `/newbot` | `TELEGRAM_BOT_TOKEN` |
| Your chat id | after deploy, send `/start` to your bot — it replies with your id | `TELEGRAM_CHAT_ID` |
| Email sending (your address) | Gmail: enable 2-step verification → **App passwords** → create one | `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=you@gmail.com`, `SMTP_PASSWORD=<app password>`, `SMTP_FROM=Your Name <you@gmail.com>` |
| Adzuna (optional, more jobs) | developer.adzuna.com | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` |

Also set: `JWT_SECRET` (long random string), `OWNER_EMAIL=<the email you register with>`, `TIMEZONE`, `AUTOPILOT_HOUR`.

## 2. Server

1. Create an Ubuntu 24.04 VPS, add your SSH key.
2. Point a domain's A record at the server IP — or skip that and use `<ip-with-dashes>.sslip.io`.
3. On the server:
   ```bash
   curl -fsSL https://get.docker.com | sh
   git clone <your repo> eurojobmatch && cd eurojobmatch     # or scp the folder
   cp .env.prod.example .env && nano .env                    # DOMAIN, POSTGRES_PASSWORD
   cp backend/.env.example backend/.env && nano backend/.env # values from step 1
   docker compose -f docker-compose.prod.yml up -d --build
   ```
4. Open `https://<DOMAIN>`, register **your** account, upload your CV, set preferred countries, and turn on
   the autopilot (🤖 Autopilot page).
5. Lock the door: set `ALLOW_REGISTRATION=false` in `backend/.env`, then
   `docker compose -f docker-compose.prod.yml up -d api`.
6. Send `/start` to your Telegram bot → copy the chat id into `TELEGRAM_CHAT_ID` → restart `api` again.
   Test with `/run`.

## 3. Daily use

- **Morning (AUTOPILOT_HOUR):** Telegram message "N applications ready", then one message per job:
  - 📤 **Send application** — emails the employer from your Gmail with the cover letter and your CV attached (BCC to you).
  - 🔗 **Open job** + ✅ **I applied** — for jobs that use a website form; 📝 **Letter** gives you the text to paste.
  - ⏭ **Skip**.
- Want to edit a letter first? Open the Autopilot page on the website — edits sync back to Telegram.
- `/today` re-lists what's waiting; `/run` prepares new ones immediately.

## 4. Maintenance

```bash
docker compose -f docker-compose.prod.yml logs -f api        # what the autopilot did
docker compose -f docker-compose.prod.yml exec db pg_dump -U eurojob eurojob > backup.sql   # backup
git pull && docker compose -f docker-compose.prod.yml up -d --build                         # update
```
