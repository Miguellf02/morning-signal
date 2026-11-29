# Setup checklist (~5 minutes)

Everything else is already done. Run the commands from the repo root; `gh` infers the repo.

## 1. Create a Gmail App Password
1. Turn on 2-Step Verification for the sending Gmail account.
2. Open <https://myaccount.google.com/apppasswords>, create one named `morning-signal`, and copy the 16-character password.

## 2. Generate the Claude Code OAuth token
```bash
claude setup-token
```
Log in in the browser, then copy the printed token. It's valid for 1 year: set a reminder to rerun this and update the secret.

## 3. Set the 5 GitHub secrets
```bash
gh secret set CLAUDE_CODE_OAUTH_TOKEN          # paste the token from step 2, then Enter
gh secret set GMAIL_USER --body "you@example.com"
gh secret set GMAIL_APP_PASSWORD               # paste the App Password from step 1 (spaces are fine)
gh secret set RECIPIENT_EMAIL --body "you@example.com"
gh secret set PROFILE_MD < profile.local.md
gh secret list                                 # expect exactly these 5
```
Never add an `ANTHROPIC_API_KEY` secret: the workflow fails on purpose if one exists.

## 4. Set your GitHub noreply email for future local commits
Find your noreply address at <https://github.com/settings/emails> (it looks like `12345678+USERNAME@users.noreply.github.com`) and enable **"Keep my email addresses private"**.
```bash
git config user.name  "YOUR_GITHUB_USERNAME"
git config user.email "12345678+YOUR_GITHUB_USERNAME@users.noreply.github.com"
```

## 5. Trigger the first run, bypassing the guard
```bash
gh workflow run daily.yml -f force=true
gh run watch
```

## 6. Check your inbox
The email arrives with the subject `☀️ <headline>`. If it's in Spam, mark it **Not spam** so future ones land in the inbox. After this it runs by itself at ~07:45 every morning.
