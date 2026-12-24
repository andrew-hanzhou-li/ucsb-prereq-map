# Claude chat on the site (Andrew only)

A chat box on Stepwise that sends Andrew's requests to Claude, with the page he's looking at attached, so he doesn't need screenshots. You can type in it or speak.

## How it works

1. `site/campus.js` loads `site/claude-chat.js` only on a browser that has set the box up, or on an address with `?claude`. Other visitors never download it, and the one-file copy leaves it out.
2. Each message becomes a GitHub issue (the first message of a chat) or a comment on that issue. It starts with `@claude`, and a folded "Page state" block holds the page address, campus, view, programs, selected course, window size, browser, recent script errors and, when "Attach my plan" is ticked, the plan's share link. The address is put together from the campus, programs and course that the site knows, and the selected course is named only if the program has it, so text somebody added to a link isn't sent. Without the tick, a plan in the page address is cut off too.
3. The "Claude" workflow (`.github/workflows/claude.yml`) runs `anthropics/claude-code-action`. Claude reads the repo's `CLAUDE.md`, makes the change on a `claude/issue-N-...` branch, runs the tests and replies on the issue with a link to open a pull request. Its commits are authored as andrew-hanzhou-li. It is told never to push to `main`. The branch rule in setup step 4 makes sure of that.
4. The box checks the issue every 15 seconds while Claude works and shows the reply as plain text. Every HTML tag in a reply is dropped first, and only `https` links are kept.

## Who can use it

- The box sends with a GitHub token that Andrew makes for this repository only. It won't save a token that belongs to any other account, or a classic token (`ghp_`), which opens every repository he has.
- On the device, the token is locked with a password (PBKDF2 with 310,000 rounds, then AES-GCM, both in the browser). After a tab is unlocked, the token stays in that tab's session storage until the tab closes or Lock is pressed.
- The workflow runs only for messages from Andrew's account, and the action also refuses anyone without write access to the repository.
- It runs only on issues and pull requests that Andrew opened himself. Claude reads the title and text of the issue it's called on, so a stranger's words would reach it as part of Andrew's request. `@claude` in a comment on somebody else's issue does nothing: open a new issue, or use the box, and say what to fix.
- Anyone can comment on a public issue, so other people's comments are left out twice: the box shows only his messages and the workflow's replies (`github-actions[bot]`), and the workflow gives Claude only Andrew's comments and its own replies (`include_comments_by_actor`).
- The token can only write issues, but an issue from Andrew's account starts Claude, and Claude can change code on a branch. So treat the token and the password like a key to the repository. If a device is lost, delete the token on GitHub (Settings, Developer settings, Personal access tokens).

The chats are issues on a public repository, so anyone can read them. Grades and transcripts are never sent, and the plan is sent only when its box is ticked.

## Voice

The Speak button uses the browser's own speech recognition (Chrome, Edge and Safari have it). Chrome sends the audio to Google to turn it into text. Firefox has none, so the button doesn't show there.

## Setting it up (once)

1. Give the workflow access to Claude. In PowerShell, run `claude setup-token` (it needs Claude Pro or Max) and copy the token it prints. Then run this and paste the token when it asks, so the token never lands in your shell history:

   ```
   gh secret set CLAUDE_CODE_OAUTH_TOKEN -R andrew-hanzhou-li/ucsb-prereq-map
   ```

2. Make the token for the box at https://github.com/settings/personal-access-tokens/new:
   - Repository access: "Only select repositories", then `ucsb-prereq-map`.
   - Permissions: Issues, "Read and write".
   - Expiration: 90 days is a good default. When it expires, press "Forget this device" in the box and set it up again.
3. Open https://stepwise.duckdns.org/?claude, paste the token, choose a password of at least 12 characters (a few words is easiest) and press Save.
4. Protect `main`, so nothing reaches it without a pull request: on GitHub, Settings, Rules, Rulesets, New branch ruleset. Target the default branch, tick "Require a pull request before merging", leave the approvals at 0, and add the Repository admin role to the bypass list so your own pushes keep working. Anything else that pushes straight to `main`, such as a Claude cloud session, needs to be on that list too or to open pull requests instead.
5. Send a short test message, such as "Reply with the campus I'm looking at". The first reply takes a few minutes, because the workflow installs Playwright and Claude Code.

After that, the Claude button shows on that browser on every page. Unlock it with the password once per tab.

## Limits

- A reply takes a few minutes, because each message starts a new workflow run.
- A change shows on the live site only after Andrew opens the pull request, the tests pass and he merges it.
- The workflow can't change files in `.github/workflows/`, because GitHub doesn't let a workflow's own token do that.
- Every run uses Andrew's Claude plan limits.

## Tests

The site test part `chat` (`python3 tests/test_site.py 8765 chat`) fakes GitHub with `page.route`, so it never touches the real repository. It checks:
- Other visitors don't download the box.
- Someone else's token and a classic token are refused, and the saved token is never plain text.
- A message's issue and page state are right, and the plan goes only when ticked.
- Replies show as safe text, and strangers' comments are left out.
- A shared plan in the address is cut off unless the plan is attached, and an expired token says so instead of retrying.
- Voice fills the message box.
- Lock and unlock work, and the box fits a phone screen.

The part `safety` checks what a stranger could try: a plan link with hidden words in it, another app's comment, and the site inside another site's page, where the box doesn't load.
