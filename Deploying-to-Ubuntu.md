# Deploying sentry-autofix on Ubuntu

Steps for running the automation on an Ubuntu server (22.04 or 24.04, e.g.
EC2).

**Assumptions**

- You're logged in over SSH to the account the tool will run as.
- That account can use `sudo` (only needed for installing packages).
- Every step below is run in that account. The tool uses its own
  credentials from `.env`, so it doesn't depend on any person's login.

No inbound ports are needed: every call the tool makes is outbound (Sentry,
GitHub, Anthropic or Bedrock), so the security group only needs SSH.

## 1. Install system packages

```bash
sudo apt update
sudo apt install -y git python3 curl ca-certificates cron
sudo systemctl enable --now cron
```

GitHub CLI (`gh`), from GitHub's official apt repo:

```bash
sudo mkdir -p -m 755 /etc/apt/keyrings
curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
  | sudo tee /etc/apt/keyrings/githubcli-archive-keyring.gpg > /dev/null
sudo chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) \
signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] \
https://cli.github.com/packages stable main" \
  | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
sudo apt update && sudo apt install -y gh
```

## 2. Install Claude Code

```bash
curl -fsSL https://claude.ai/install.sh | bash
~/.local/bin/claude --version
```

The native installer puts `claude` in `~/.local/bin`, which `bin/run.sh`
already adds to `PATH` for cron. (Alternative: install Node.js 18+ and
`npm install -g @anthropic-ai/claude-code`.)

## 3. Get the code

```bash
cd ~
git clone https://github.com/jgheithcock/sentry-automation.git
cd ~/sentry-automation/sentry-autofix
```

If the repo is private, don't give `GH_TOKEN` access to it (the fix agent must
never be able to write to its own prompt and settings). Use a read-only
**deploy key** on that repo instead, or copy the folder up with
`scp -r` / `rsync` from your laptop (leave out `.env`, `logs/` and `work/`).

## 4. Set the git identity

The agent commits on `claude/*` branches. Use the bot account's identity:

```bash
git config --global user.name  "sentry-autofix bot"
git config --global user.email "BOT_ACCOUNT@users.noreply.github.com"
```

## 5. Create `.env`

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Use this machine's production credentials, not the ones from your laptop:

| Setting | Value |
|---|---|
| `GH_TOKEN` | Bot account / GitHub App token, scoped to the target repos only (Contents, Issues, Pull requests: RW; Metadata: R) |
| `SENTRY_TOKEN` | Sentry internal-integration token (Issue & Event: Read, Project: Read) |
| `SENTRY_ORG`, `SENTRY_API_BASE` | Your Sentry org slug and API URL |
| `AUTOFIX_PROJECTS` | `sentry-project=owner/repo` pairs, comma-separated |
| Claude | One of: `ANTHROPIC_API_KEY` (Console key, `sk-ant-api03-`), **or** `CLAUDE_CODE_USE_BEDROCK=1` + `AWS_REGION`, **or** a subscription token (below) |

Notes:

- **Subscription token instead of an API key:** run `claude setup-token`
  (on any machine with a browser), signed in as the bot's seat on the
  company Team/Enterprise plan. It prints a one-year token starting
  `sk-ant-oat01-`. In `.env`, leave `ANTHROPIC_API_KEY` empty and set:
  ```
  CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-...
  ```
  This token only works through Claude Code, never as `ANTHROPIC_API_KEY`
  (that gives a 401). Usage counts against that seat's plan limits, and the
  token expires after a year, so note the renewal date.
- **Quick test before you have a token (optional):** run `claude`, type
  `/login`, open the URL it shows in a browser on your own machine, and paste
  the code back into the SSH session. Then set `AUTOFIX_CLAUDE_LOGIN=1` in
  `.env` instead of a token. When you switch to the real credential, remove
  that line and run `claude` → `/logout`, so no personal sign-in is left on
  the server.
- For Bedrock, attach an instance IAM role that allows
  `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` for the
  Claude models in that region. No AWS keys go in `.env`.
- Optional first pass: point `AUTOFIX_PROJECTS` at your sandbox test repo,
  confirm you get a draft PR, then switch it to the real projects.

## 6. Check the setup

```bash
python3 -m autofix doctor          # read-only checks
python3 -m autofix doctor --full   # also tests write access
```

`doctor` checks `gh`, `git`, `claude`, the git identity, the tokens and repo
access, and warns if the `python3` on `PATH` isn't the one running the tool.
Fix anything it reports before going on. If it says a Python package is
missing, install the Ubuntu package it names (e.g.
`sudo apt install python3-tomli` on 22.04).

## 7. Dry run, then one real run

```bash
python3 -m autofix all --dry-run   # shows what it would file; changes nothing
bin/run.sh                         # one real run
tail -n 50 logs/$(date +%F).log
```

Check GitHub for the new issues and, once the agent finishes, a draft PR or
a `needs-human` label.

## 8. Schedule it

```bash
crontab -e
```

Add (every 15 minutes):

```
*/15 * * * * cd $HOME/sentry-automation/sentry-autofix && bin/run.sh >> logs/cron.log 2>&1
```

This line is the only on switch. Remove it to turn the tool off. Runs can't
overlap: a run that starts while another is still going exits right away.

Optional housekeeping (old logs and clones in `work/` pile up):

```
30 3 * * * cd $HOME/sentry-automation/sentry-autofix && find logs -name '*.log' -mtime +30 -delete && find work -mindepth 1 -maxdepth 1 -mtime +14 -exec rm -rf {} +
```

## 9. Check it's running

```bash
cd ~/sentry-automation/sentry-autofix
tail -f logs/cron.log                # cron output, incl. startup errors
less logs/$(date +%F).log            # tool log
ls -t work/ | head                   # latest clones and agent output
```

## Updating

```bash
cd ~/sentry-automation && git pull
cd sentry-autofix && python3 -m autofix doctor
```

`.env`, `logs/` and `work/` are git-ignored, so a pull leaves them alone.

## Troubleshooting

- **Nothing in `cron.log`:** check `crontab -l` and
  `systemctl status cron`.
- **`claude` or `gh` not found under cron:** `claude` must be in
  `~/.local/bin` or `/usr/local/bin` (the paths `bin/run.sh` adds).
- **GitHub 404 on a repo:** `GH_TOKEN` doesn't cover it. Check with
  `gh api -i repos/OWNER/REPO`; for a fine-grained token, the resource owner
  must be the org, and the repo must be in its list.
- **Sentry returns 0 issues:** the `sync` log line shows the query; run it
  in the Sentry UI to compare.
