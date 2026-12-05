# Deploying YojanaMitra

Step by step, for a first deployment. At the end:

- **the API** runs on one Oracle Cloud Always Free VM, at
  `https://<your IP with dashes>.sslip.io` (no domain to buy), with HTTPS
  from Caddy;
- **the frontend** runs on Cloudflare Workers, at
  `https://yojanamitra.<your-subdomain>.workers.dev`.

Both are free. You run every command yourself: on your Mac (**Mac**) or on
the VM over SSH (**VM**). Nothing here uploads anything without you running
it.

What you need: an Oracle Cloud account, a Cloudflare account, a Google
account for a new Gemini project, a second Groq account, and this repo
with `data/` restored (README, "Running it locally").

Contents:
1. [Create the VM](#1-create-the-vm)
2. [Open ports 80 and 443](#2-open-ports-80-and-443)
3. [Get separate LLM keys for the deployment](#3-get-separate-llm-keys-for-the-deployment)
4. [Secure the VM](#4-secure-the-vm)
5. [Install Docker](#5-install-docker)
6. [Copy the code and the data archive](#6-copy-the-code-and-the-data-archive)
7. [Configure](#7-configure)
8. [Build and start the API](#8-build-and-start-the-api)
9. [Deploy the frontend to Cloudflare](#9-deploy-the-frontend-to-cloudflare)
10. [Restart daily (the cache clean-up)](#10-restart-daily-the-cache-clean-up)
11. [Smoke test](#11-smoke-test)
12. [Reading the logs](#12-reading-the-logs)
13. [Updating](#13-updating)
14. [Rolling back](#14-rolling-back)
15. [Your own domain later](#15-your-own-domain-later)

Appendices: [A. Troubleshooting](#a-troubleshooting),
[B. Hugging Face PRO instead](#b-hugging-face-pro-instead).

---

## 1. Create the VM

In the Oracle Cloud console: **Compute → Instances → Create instance**.

- **Name:** `yojanamitra`.
- **Image:** Canonical Ubuntu 24.04. With an Ampere shape, the console
  picks the aarch64 build itself.
- **Shape:** Ampere, **VM.Standard.A1.Flex**, **2 OCPUs, 12 GB memory**.
  This is inside the Always Free allowance.
- **Networking:** create a new virtual cloud network with a public subnet,
  and assign a **public IPv4 address**.
- **SSH keys:** upload your public key. If you have none, create one on
  your **Mac** first and upload the `.pub` file:

  ```bash
  ssh-keygen -t ed25519 -f ~/.ssh/yojanamitra -C yojanamitra
  cat ~/.ssh/yojanamitra.pub
  ```

- **Boot volume:** the default (about 47 GB) is enough. The image is a few
  GB, the data about 200 MB.

When it is running, note its **public IP**, for example `129.146.12.34`.
Your API's name is then that IP with dashes, plus `.sslip.io`:
`129-146-12-34.sslip.io`. sslip.io answers every such name with the IP in
it, so no DNS setup is needed.

Log in from your **Mac**:

```bash
ssh -i ~/.ssh/yojanamitra ubuntu@129.146.12.34
```

(Every `ubuntu@<VM-IP>` below means this login; add `-i ~/.ssh/yojanamitra`
if you made a new key, or put it in `~/.ssh/config`.)

**"Out of capacity for shape VM.Standard.A1.Flex".** A1 machines are often
all taken in popular regions. Your choices:

- **Try again later.** Capacity comes and goes during the day; trying by
  hand every few hours usually works within a day or two.
- **Try another availability domain** in the same create dialog, if your
  region has more than one.
- **Start smaller,** 1 OCPU and 6 GB, and resize to 2/12 later (**Edit →
  Shape** on the stopped instance). 6 GB runs the API, with less room.
- **Upgrade the account to Pay As You Go.** Always Free resources stay
  free, and A1 capacity is much easier to get. Oracle asks for a card; set
  a budget alert (**Billing → Budgets**, e.g. 1 USD) so any charge is
  noticed at once.

Oracle may reclaim an Always Free instance it considers idle. Check the
current rule under "Always Free Resources" in Oracle's documentation; a Pay
As You Go account is not subject to it.

## 2. Open ports 80 and 443

Two firewalls must both let HTTP and HTTPS in. Caddy needs port 80 too, to
get its certificate.

**a. The OCI security list** (console): **Networking → Virtual cloud
networks →** your network **→** its public subnet **→ Default Security List
→ Add Ingress Rules**. Add two rules:

| Source CIDR | IP protocol | Destination port |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |
| `0.0.0.0/0` | TCP | `443` |

(Optionally a third, UDP 443, for HTTP/3.)

**b. The VM's own iptables** (**VM**). Oracle's Ubuntu image rejects
everything but SSH. Insert the rules before its REJECT line, and save them:

```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p udp --dport 443 -j ACCEPT
sudo netfilter-persistent save
sudo iptables -L INPUT -n --line-numbers
```

In the list, the three ACCEPT lines must come **before** the line
`REJECT all ... reject-with icmp-host-prohibited`.

Don't enable `ufw` on this image: it fights with these rules.

## 3. Get separate LLM keys for the deployment

Use **new** keys for the public site, not the ones in your `.env`:

- **Gemini:** in Google AI Studio, **create a new project**, then create an
  API key in it. Gemini's free limits count **per project**, not per key: a
  new key in your existing project would share its quota.
- **Groq:** create the key under a **separate Groq account**. Groq's limits
  count **per organisation** (for `openai/gpt-oss-120b` on the free plan:
  30 requests a minute, 1,000 a day, 8,000 tokens a minute, 200,000 tokens
  a day).

**Why:** anyone can call the public API. Its traffic, or someone abusing
it, must not use up the quota you develop and evaluate with, and an
evaluation run must not starve the site. Read both providers' terms first:
separating workloads into their own project or organisation is normal, but
using extra accounts only to multiply free quota may not be allowed.

**What it buys:** a new search makes about 2–3 LLM calls and uses roughly
6,000–8,000 tokens (an estimate). On Groq's 200,000 tokens a day that is
about 25–33 searches, plus what Gemini's free tier gives. Hence the global
cap of 40 new searches a day ([README, "Limits"](README.md#limits)).
Answers from the cache cost nothing.

Keep the keys for step 7. Never paste them into a chat, an issue or a
commit.

## 4. Secure the VM

On the **VM**.

**SSH with keys only.** Oracle's image already refuses passwords; this
makes it explicit and stops root logins:

```bash
sudo tee /etc/ssh/sshd_config.d/60-yojanamitra.conf > /dev/null <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
sudo sshd -t && sudo systemctl reload ssh
```

Before closing this session, open a **second** terminal and check you can
still log in with `ssh ubuntu@<VM-IP>`.

**Automatic security updates:**

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unattended-upgrades
sudo dpkg-reconfigure -f noninteractive unattended-upgrades
cat /etc/apt/apt.conf.d/20auto-upgrades
```

Both lines of that file must end in `"1";`. Security updates then install
daily. Some need a reboot (`/var/run/reboot-required` exists); reboot by
hand now and then (`sudo reboot`), and everything comes back by itself
(`restart: unless-stopped`).

**The clock:** check `timedatectl` says `Time zone: Etc/UTC`. If not:
`sudo timedatectl set-timezone Etc/UTC`.

## 5. Install Docker

On the **VM**, Docker's own packages:

```bash
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker ubuntu
exit
```

Log in again (the group takes effect at login), then check:

```bash
docker run --rm hello-world
docker compose version
```

Docker's packages come from Docker's repository, which automatic updates
don't cover: run `sudo apt update && sudo apt upgrade -y` once a month.

## 6. Copy the code and the data archive

On your **Mac**, in the repo. The VM gets the **committed** code, so commit
first.

**a. Build the data archive** (a few minutes; it loads bge-m3 but makes no
LLM call and doesn't write to `data/`):

```bash
python scripts/make_data_archive.py
```

It writes `~/yojanamitra-archives/yojanamitra-data-<date>-<hash>.tar.gz`
and its `.sha256` file, and prints the commands below with the real name
filled in. Note the gold id it names "for the smoke test" (step 11).

What it holds: `data/interim`, `data/index` and the **demo cache**: only
cache entries for the gold set's own descriptions (written for the
project), the follow-up questions' wording, and the explanations those
gold queries use. Your own `data/cache` never goes in.

**b. Copy the code** (no GitHub access needed on the VM):

```bash
VM=ubuntu@129.146.12.34                      # your VM
ssh $VM 'mkdir -p ~/yojanamitra/deploy/archive'
git archive --format=tar HEAD | ssh $VM 'tar -x -C ~/yojanamitra'
git rev-parse --short HEAD                   # note it: the image's tag in step 7
```

**c. Copy the archive and check it arrived whole:**

```bash
A=~/yojanamitra-archives/yojanamitra-data-<date>-<hash>.tar.gz   # the name it printed
scp "$A" "$A.sha256" $VM:~/yojanamitra/deploy/archive/
ssh $VM "cd ~/yojanamitra/deploy/archive && sha256sum -c $(basename "$A").sha256"
```

The last line must print `...: OK`. The container checks it again at every
start.

## 7. Configure

On the **VM**:

```bash
cd ~/yojanamitra
cp deploy/backend.env.example deploy/backend.env
chmod 600 deploy/backend.env
openssl rand -hex 32          # a health token: copy it into HEALTH_TOKEN below
nano deploy/backend.env
```

Fill in:

| Variable | Value |
|---|---|
| `GEMINI_API_KEY`, `GROQ_API_KEY` | the new keys from step 3 |
| `UNIT_GUARD`, `DOB_AGE`, `FACT_PAIRING` | `1` each |
| `HEALTH_TOKEN` | the value `openssl` printed |
| `DATA_ARCHIVE` | the archive's file name, e.g. `yojanamitra-data-20261203-cc2e6c8263a8.tar.gz` |
| `ALLOWED_ORIGINS` | leave blank for now; step 9 gives the value |
| the limits | leave blank for the defaults (2 at once; 5 a minute and 30 a day per IP; 40 new searches a day in all), or set your own ([README, "Limits"](README.md#limits)) |

Leave `TRUSTED_PROXY_IPS` blank: `docker-compose.yml` sets it to Caddy's
address.

Then the two values compose itself needs, in `~/yojanamitra/.env` (no keys
in this file):

```bash
printf 'YM_HOST=%s\nYM_TAG=%s\n' 129-146-12-34.sslip.io <commit from step 6> > ~/yojanamitra/.env
```

## 8. Build and start the API

On the **VM**:

```bash
cd ~/yojanamitra
docker compose --profile vm build backend
docker compose --profile vm up -d
docker compose logs -f backend
```

- **The build** takes about 20 minutes the first time (19 on the Mac it
  was tried on), mostly downloading CPU-only torch, the pinned
  requirements and bge-m3 (2.3 GB), which is checked to load offline
  inside the image. The image is about 5.7 GB.
- **The first start** unpacks the archive, rebuilds `chunks.jsonl`, then
  loads bge-m3 and the index: about 40 seconds on the Mac it was tried
  on, likely longer on the A1. Wait for
  `Application startup complete`, then press Ctrl-C (the server keeps
  running).
- **The certificate:** `docker compose logs caddy | grep -i "certificate obtained"`.
  If it isn't there after a minute, see
  [Troubleshooting](#a-troubleshooting).
- `docker compose ps` shows the backend `healthy` once it answers
  `/health`.

## 9. Deploy the frontend to Cloudflare

On your **Mac**, in `frontend/`:

```bash
cd frontend
npx wrangler login
```

This opens the browser: log in to Cloudflare and allow access. The first
time, Cloudflare asks you to choose your `workers.dev` subdomain (also under
**Workers & Pages** in the dashboard).

Build with the API's address built in, and deploy as the Worker
`yojanamitra`:

```bash
VITE_API_BASE_URL=https://129-146-12-34.sslip.io VITE_REQUEST_TIMEOUT_MS=120000 npm run build
grep -rlF "129-146-12-34.sslip.io" .output/public | head -1     # must print a file: the URL is in the build
npx wrangler deploy --config .output/server/wrangler.json --name yojanamitra
```

Variables set in the shell win over `frontend/.env`, so the build uses the
VM's URL even though `.env` says `localhost`. Wrangler prints the site's
address, `https://yojanamitra.<your-subdomain>.workers.dev`.

Now let that origin call the API. On the **VM**, set it in
`deploy/backend.env` (exactly, no trailing slash):

```
ALLOWED_ORIGINS=https://yojanamitra.<your-subdomain>.workers.dev
```

and recreate the backend so it reads the file again (`restart` doesn't):

```bash
cd ~/yojanamitra && docker compose --profile vm up -d --force-recreate backend
```

## 10. Restart daily (the cache clean-up)

The cache keeps what visitors typed. The container deletes entries older
than `CACHE_MAX_AGE_DAYS` (7) at every start, so the backend restarts once a
day, at 00:05 UTC (05:35 in India). That is also when the limits' counters
reset anyway, and the site is down for a minute or two while bge-m3 loads
(the page says "starting up").

On the **VM**, a systemd timer:

```bash
sudo tee /etc/systemd/system/yojanamitra-restart.service > /dev/null <<'EOF'
[Unit]
Description=Restart the YojanaMitra backend (deletes cache entries older than CACHE_MAX_AGE_DAYS)
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
User=ubuntu
WorkingDirectory=/home/ubuntu/yojanamitra
ExecStart=/usr/bin/docker compose restart backend
EOF

sudo tee /etc/systemd/system/yojanamitra-restart.timer > /dev/null <<'EOF'
[Unit]
Description=Daily restart of the YojanaMitra backend

[Timer]
OnCalendar=*-*-* 00:05:00 UTC
Persistent=true

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now yojanamitra-restart.timer
systemctl list-timers yojanamitra-restart.timer
```

To check it ran: `journalctl -u yojanamitra-restart.service --since yesterday`,
and `docker compose logs backend | grep "entrypoint: cache"` shows what each
start removed (counts only).

## 11. Smoke test

From your **Mac**. Each request below counts toward your own per-IP limit
(5 a minute, 30 a day); wait a minute between parts.

```bash
H=https://129-146-12-34.sslip.io
```

**a. Health:**

```bash
curl -s $H/health                                                   # {"status":"ok"}
curl -s -H "X-Health-Token: <your token>" $H/health | python3 -m json.tool
```

The second shows `"flags": {"UNIT_GUARD": true, "DOB_AGE": true,
"FACT_PAIRING": true}` and each provider with its keys available.

**b. One cached gold query** (no LLM call, about 2 seconds). Use the gold
id `make_data_archive.py` named (step 6a); in the repo:

```bash
python3 -c 'import json, sys; r = next(r for r in map(json.loads, open("data/gold/gold_set.jsonl")) if r["id"] == sys.argv[1]); print(json.dumps({"query": r["description"], "language": r["language"]}))' <gold id> > /tmp/ym-gold.json
curl -s -o /dev/null -w '%{http_code} in %{time_total}s\n' -H 'Content-Type: application/json' -d @/tmp/ym-gold.json $H/match
```

Expect `200` in a few seconds, and no `[gemini]` or `[groq]` line in
`docker compose logs backend` for it.

**c. One new query** (this one spends quota: 2–3 LLM calls, and 1 of the
day's 40 new searches):

```bash
curl -s -o /dev/null -w '%{http_code} in %{time_total}s\n' -H 'Content-Type: application/json' \
  -d '{"query": "I am a 35 year old weaver in Andhra Pradesh. My family earns 1 lakh a year.", "language": "en"}' $H/match
```

Expect `200` in 15–60 seconds, and `[gemini]` or `[groq]` "answered" lines
in the log.

**d. The rate limit** (a minute after c; cached, so no quota):

```bash
for i in 1 2 3 4 5 6; do curl -s -o /dev/null -w '%{http_code} ' -H 'Content-Type: application/json' -d @/tmp/ym-gold.json $H/match; done; echo
```

Expect `200 200 200 200 200 429`. And an unknown language is refused:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -H 'Content-Type: application/json' -d '{"query": "test", "language": "fr"}' $H/match    # 422
```

**e. The site:** open `https://yojanamitra.<your-subdomain>.workers.dev`,
search, and try the microphone (it needs HTTPS, which both sides now have).
In the browser's console there must be no CORS error.

## 12. Reading the logs

On the **VM**:

```bash
cd ~/yojanamitra
docker compose logs backend | grep -E "entrypoint:|flags:|limits:"
```

A good start looks like this:

```
entrypoint: data: unpacked yojanamitra-data-....tar.gz (sha256 cc2e6c8263a8…); 213 demo cache entries added
entrypoint: chunks.jsonl rebuilt; it matches the index manifest
entrypoint: cache: understand.jsonl: kept 115, removed 0 older than 7 days
entrypoint: cache: generate.jsonl: kept 98, removed 0 older than 7 days
entrypoint: starting the API: one uvicorn worker
INFO:     flags: UNIT_GUARD=on DOB_AGE=on FACT_PAIRING=on
INFO:     limits: concurrent=2 per_ip=5/min,30/day global_cap=40/day trusted_proxies=1 health_token=set
```

- **The flags line** names each flag and on/off, nothing else. All three
  must say `on`. One that says `off` isn't exactly `1` in
  `deploy/backend.env`: fix it and run
  `docker compose --profile vm up -d --force-recreate backend`.
- **The limits line** shows the numbers in force; `trusted_proxies=1`
  means Caddy's address is set, and `health_token=set` that the token is
  (never its value).
- **`entrypoint: refusing to start: ...`** names what didn't match (the
  archive's hash, an entry in it, the chunks against the index manifest).
  The container then restarts and refuses again until it is fixed: see
  [Troubleshooting](#a-troubleshooting).
- **`/match refused: cap`** (or `minute`, `day`, `busy`) is a request a
  limit turned away: the reason only, never an address or a text. To count
  today's: `docker compose logs --since 24h backend | grep -c "refused: cap"`.
- **`[gemini] ... answered`, `[groq] ...`** lines are LLM calls, with the
  key's name (never its value) and the time taken.

Logs don't hold what people typed. Caddy keeps no access log.

## 13. Updating

**New code** (after committing, on your **Mac**):

```bash
VM=ubuntu@129.146.12.34
git archive --format=tar HEAD | ssh $VM 'tar -x -C ~/yojanamitra'
TAG=$(git rev-parse --short HEAD)
ssh $VM "cd ~/yojanamitra && sed -i 's/^YM_TAG=.*/YM_TAG=$TAG/' .env && docker compose --profile vm build backend && docker compose --profile vm up -d"
```

Each version's image keeps its own tag, so the previous one stays for a
rollback. Images are about 5.7 GB each and the boot volume about 47 GB: keep
the current and the previous one, and remove older ones
(`docker image ls yojanamitra-backend`, then
`docker image rm yojanamitra-backend:<old tag>`; `df -h /` shows the free
space). A file deleted from the repo stays on the VM until you delete it;
that is harmless.

**New data:** build a new archive (step 6a), copy it as in 6c (keep the old
one), set `DATA_ARCHIVE` in `deploy/backend.env` to the new name, and run
`docker compose --profile vm up -d --force-recreate backend`. The container
unpacks it at start. The cache volume keeps what was cached.

**New frontend:** rebuild and deploy as in step 9 (the `npm run build` and
`npx wrangler deploy` lines).

**Changing a limit or a flag:** edit `deploy/backend.env`, then
`docker compose --profile vm up -d --force-recreate backend`.

## 14. Rolling back

**The API, to an earlier version** (on the **VM**):

```bash
docker image ls yojanamitra-backend            # each version's tag
cd ~/yojanamitra && sed -i 's/^YM_TAG=.*/YM_TAG=<earlier tag>/' .env
docker compose --profile vm up -d backend
```

If `docker-compose.yml` or `deploy/Caddyfile` also changed in between, copy
that version's code first (on the **Mac**):
`git archive --format=tar <earlier commit> | ssh $VM 'tar -x -C ~/yojanamitra'`.

**The data:** set `DATA_ARCHIVE` back to the previous archive's name (it is
still in `deploy/archive/`) and run
`docker compose --profile vm up -d --force-recreate backend`.

**The frontend:** in the Cloudflare dashboard, **Workers & Pages →
yojanamitra → Deployments**, choose the earlier one and **Rollback**.
(`npx wrangler rollback` does the same from the terminal.)

**Stop spending quota at once,** without taking the site down: set
`GLOBAL_DAILY_CAP=0` in `deploy/backend.env` and recreate the backend.
Cached answers still work; new searches get "today's new searches are used
up". To take the API down entirely: `docker compose --profile vm stop`.

## 15. Your own domain later

1. Add an `A` record, e.g. `api.example.org`, pointing at the VM's IP.
2. On the **VM**, set `YM_HOST=api.example.org` in `~/yojanamitra/.env`
   and run `docker compose --profile vm up -d caddy`. Caddy gets the new
   certificate by itself.
3. Rebuild and deploy the frontend with
   `VITE_API_BASE_URL=https://api.example.org` (step 9).
4. If the frontend moves to your domain as well (Cloudflare: **Workers &
   Pages → yojanamitra → Settings → Domains & Routes**), put its new origin
   in `ALLOWED_ORIGINS` and recreate the backend.

---

## A. Troubleshooting

- **No certificate** (`docker compose logs caddy` shows ACME errors): port
  80 or 443 isn't reachable. Check both firewalls (step 2), then
  `sudo iptables -L FORWARD -n --line-numbers`: Docker's chains
  (`DOCKER-USER`, `DOCKER-FORWARD` or `DOCKER`) must come before any
  `REJECT` line. `sudo systemctl restart docker` puts them back on top.
  If the log says a certificate authority refused for a rate limit, wait
  and run `docker compose --profile vm restart caddy` later, or use your
  own domain (step 15).
- **`refusing to start: ... does not match its .sha256 file`:** the copy is
  damaged; copy it again (step 6c).
- **`refusing to start: 0 data archives`** or **`2 data archives`:** set
  `DATA_ARCHIVE` to the file's name, and check it is in
  `~/yojanamitra/deploy/archive/`.
- **`refusing to start: chunks.jsonl ... does not match`:** the archive's
  `interim/` and `index/` were not built together. Rebuild the archive from
  a checkout whose `data/` passes `python scripts/restore_data_backup.py --check`.
- **The browser says "We can't reach the server"** and the console shows
  a CORS error: `ALLOWED_ORIGINS` must be exactly the Worker's origin
  (`https://`, no trailing slash), and the backend recreated after the
  change.
- **The page says "starting up" for long:** `docker compose logs backend`
  shows how far the start got. Loading bge-m3 takes a minute or two on the
  A1.
- **Many "busy" (503) answers:** two searches are already running. Raise
  `MAX_CONCURRENT_MATCH` to 3 if memory allows (`docker stats` shows it).

## B. Hugging Face PRO instead

If you choose a Hugging Face PRO Docker Space instead of the VM (the plan
from the first report): the free CPU Space can't hold a public Docker
Space for this, PRO can. Then:

- put the archive in a **new private dataset** (not the existing backup):
  `hf upload <your-user>/<new-private-dataset> <archive> <archive name> --repo-type dataset`,
  and the same for its `.sha256` file;
- give the Space a **fine-grained token with read access to that dataset
  only**, as the Space secret `HF_TOKEN`;
- set the other variables of `deploy/backend.env` as Space secrets and
  variables, and `app_port: 8000` in the Space's README.

Not built here: this repo's entrypoint reads the archive from a mounted
folder (`/archive`); a Space would need a step that downloads it with
`HF_TOKEN` into that folder first. A Space's disk is also lost at every
restart, so the cache would be too.
