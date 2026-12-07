# Setup Guide: Syncing LeetCode (`6XrM6J7Xkk`) to GitHub (`Gokul-v007`)

This project is pre-configured for:
- **Author:** Gokul V
- **GitHub:** https://github.com/Gokul-v007
- **LeetCode ID:** `6XrM6J7Xkk`

Because LeetCode submission history and source code are private to your authenticated browser session, you connect the two accounts using two repository secrets (`LEETCODE_SESSION` and `LEETCODE_CSRF_TOKEN`).

---

## 1. Create and Push the GitHub Repository

1. Go to **https://github.com/new** while signed in as `Gokul-v007`.
2. Create a repository (for example, `leetcode-solutions`). Keep it empty (do **not** add a README/license from GitHub so `git push` merges cleanly).
3. Push this local repository from PowerShell:

```powershell
cd C:\Users\GOKUL\.gemini\antigravity\scratch\leetcode-github-sync
git remote add origin https://github.com/Gokul-v007/leetcode-solutions.git
git branch -M main
git push -u origin main
```

*(Replace `leetcode-solutions` if you chose a different repository name.)*

---

## 2. Extract Your LeetCode Session Cookies

1. Open [https://leetcode.com](https://leetcode.com) in your browser and confirm you are logged into account **`6XrM6J7Xkk`**.
2. Open Developer Tools (`F12` or `Ctrl+Shift+I`).
3. Navigate to:
   - **Chrome / Edge:** `Application` tab -> `Storage` -> `Cookies` -> `https://leetcode.com`
   - **Firefox:** `Storage` tab -> `Cookies` -> `https://leetcode.com`
4. Copy the values of these two cookies:
   - `LEETCODE_SESSION`
   - `csrftoken`

> **Security note:** Never commit `.env` or paste these cookies into public files. `.gitignore` already excludes `.env`.

---

## 3. Add GitHub Repository Secrets

1. In your GitHub repository, open **Settings** -> **Secrets and variables** -> **Actions**.
2. Under **Repository secrets**, click **New repository secret** and add:
   - Name: `LEETCODE_SESSION` -> Value: *(your `LEETCODE_SESSION` cookie)*
   - Name: `LEETCODE_CSRF_TOKEN` -> Value: *(your `csrftoken` cookie)*
3. *(Optional)* Under **Variables**, you can add `GIT_COMMIT_EMAIL` set to your GitHub verified/noreply email so commits link to your contribution graph (`<id>+Gokul-v007@users.noreply.github.com`).

---

## 4. Run Your First Sync

### Option A: GitHub Actions (Automatic Daily + Manual Trigger)
1. Go to your repository's **Actions** tab -> **Sync LeetCode Solutions**.
2. Click **Run workflow** -> optionally check **Scan all historical submission pages** (`full_sync`) -> **Run workflow**.
3. The workflow runs daily at `18:00 UTC` (`23:30 IST`) and commits new accepted solutions plus updates `README.md`.

### Option B: Run Locally (Also Useful If Cloudflare Blocks Cloud Runners)
LeetCode's Cloudflare protection occasionally blocks GitHub Actions datacenter IPs (`HTTP 403`). If that happens—or for an immediate local backfill—run the sync script directly on your PC:

```powershell
cd C:\Users\GOKUL\.gemini\antigravity\scratch\leetcode-github-sync
Copy-Item .env.example .env
# Edit .env and fill in LEETCODE_SESSION and LEETCODE_CSRF_TOKEN
python sync.py --dry-run
python sync.py --full
git add -A
git commit -m "chore(sync): initial LeetCode backfill"
git push
```

After the first full backfill sets `full_backfill_done: true` in `.leetcode-sync-state.json`, subsequent runs automatically stop as soon as they reach previously synced submissions.

---

## Troubleshooting

- **HTTP 401 / Not signed in:** Your `LEETCODE_SESSION` cookie expired. Copy fresh `LEETCODE_SESSION` and `csrftoken` values from your browser and update GitHub Secrets (or `.env`).
- **HTTP 403 / Cloudflare HTML challenge:** Cloudflare blocked the GitHub Actions runner IP. Refresh cookies in your browser and run `python sync.py` locally, then `git push`.
- **Change folder organization:** Edit `"layout"` in `sync_config.json` from `"flat"` (`solutions/0001-two-sum/`) to `"difficulty"` (`solutions/Easy/0001-two-sum/`).
