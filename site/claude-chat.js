/*
  claude-chat.js: Andrew's chat with Claude, on the site itself.

  Who sees it: only a browser that has set it up, or an address with
  "?claude" in it (campus.js loads this file then; other visitors never
  download it). The one-file copy leaves it out.

  How a message reaches Claude: it becomes a GitHub issue (the first message
  of a chat) or a comment on that issue (later ones), starting "@claude" and
  ending with a folded "Page state" block: the address, campus, view,
  programs, selected course, window size and script errors, and the plan's
  share link if he ticks "Attach my plan". The "Claude" workflow
  (.github/workflows/claude.yml) answers in a comment on the issue, and this
  box shows that comment as it changes. Claude's edits go on a branch; the
  reply links to a pull request to open. Nothing reaches main until Andrew
  merges it.

  Who can use it: GitHub decides. The box sends with a GitHub token that
  Andrew makes for this repository only (Issues: read and write). The token
  must belong to his account, or the box won't save it, and the workflow
  runs only for his account (and the action also checks write access).
  On this device the token is kept locked with a password he chooses
  (PBKDF2 and AES-GCM in the browser), so he types the password to unlock
  it, once per tab. Nobody else's comments on a chat issue are shown.

  The chats are issues on a public repository, so anyone can read them.
  Grades and transcripts are never sent; the plan only when he ticks the box.

  Voice: the browser's own speech recognition (SpeechRecognition), where the
  browser has one (Chrome, Edge, Safari). Chrome sends the audio to Google
  to turn it into text. Firefox has none, so the Speak button is hidden there.
*/

const CHAT = {
  owner: "andrew-hanzhou-li",                       // the only account the box accepts
  claude: "github-actions[bot]",                    // who posts Claude's replies (the workflow)
  repo: "andrew-hanzhou-li/ucsb-prereq-map",
  api: "https://api.github.com",
  saveKey: "stepwise-claude-chat",                  // localStorage: the locked token and the open chat
  unlockedKey: "stepwise-claude-unlocked",          // sessionStorage: the token, for this tab only
  pollMs: 15000,                                    // how often to look for Claude's reply
  giveUpMs: 45 * 60 * 1000,                         // stop looking after this long
  iterations: 310000,                               // PBKDF2 rounds for the password
  stateMark: "<details><summary>Page state</summary>",
};

let chatToken = null;      // the GitHub token, once unlocked
let chatPollTimer = null;
let chatWaitingSince = 0;  // when the last message was sent (0: not waiting)
let chatListening = null;  // the speech recognizer while it listens
let chatSeenReply = "";    // Claude's last reply text, to mark a new one on the button
let chatSentCount = 0;     // how many of his messages the chat should hold, after a send
let chatPage = 0;          // which page of GitHub's comments that count is for
let chatKept = null;       // what the browser wouldn't store (blocked storage), until the tab closes

// ---------------------------------------------------------------------------
// 1. Saving: the locked token and the open chat's issue number
// ---------------------------------------------------------------------------

function chatSaved() {
  if (chatKept) return chatKept;
  try {
    return JSON.parse(localStorage.getItem(CHAT.saveKey)) || null;
  } catch (error) {
    return null;
  }
}

function saveChat(saved) {
  try {
    localStorage.setItem(CHAT.saveKey, JSON.stringify(saved));
    chatKept = null;
  } catch (error) {
    chatKept = saved;      // private window: the box works until the tab closes
  }
}

function chatIssue() {
  const saved = chatSaved();
  return saved && saved.issue ? saved.issue : null;
}

function setChatIssue(number) {
  const saved = chatSaved() || {};
  saved.issue = number;
  saveChat(saved);
}

// ---------------------------------------------------------------------------
// 2. Locking the token with a password (Web Crypto, in the browser)
// ---------------------------------------------------------------------------

function toBase64(bytes) {
  let letters = "";
  for (const b of new Uint8Array(bytes)) letters += String.fromCharCode(b);
  return btoa(letters);
}

function fromBase64(text) {
  return Uint8Array.from(atob(text), c => c.charCodeAt(0));
}

async function keyFromPassword(password, salt) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", salt: salt, iterations: CHAT.iterations, hash: "SHA-256" },
    base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

async function lockToken(token, password) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await keyFromPassword(password, salt);
  const box = await crypto.subtle.encrypt({ name: "AES-GCM", iv: iv }, key, new TextEncoder().encode(token));
  return { salt: toBase64(salt), iv: toBase64(iv), box: toBase64(box) };
}

// The token, or null when the password is wrong (AES-GCM refuses to open).
async function unlockToken(saved, password) {
  try {
    const key = await keyFromPassword(password, fromBase64(saved.salt));
    const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromBase64(saved.iv) }, key, fromBase64(saved.box));
    return new TextDecoder().decode(plain);
  } catch (error) {
    return null;
  }
}

function rememberUnlocked(token) {
  chatToken = token;
  try {
    if (token) sessionStorage.setItem(CHAT.unlockedKey, token);
    else sessionStorage.removeItem(CHAT.unlockedKey);
  } catch (error) { /* kept in memory only */ }
}

function unlockedBefore() {
  try {
    return sessionStorage.getItem(CHAT.unlockedKey);
  } catch (error) {
    return null;
  }
}

// ---------------------------------------------------------------------------
// 3. GitHub
// ---------------------------------------------------------------------------

async function github(path, method, body, token) {
  const response = await fetch(CHAT.api + path, {
    method: method || "GET",
    cache: "no-store",
    headers: {
      "Authorization": "Bearer " + (token || chatToken),
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const error = new Error("GitHub answered " + response.status);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

// The account a token belongs to.
async function tokenOwner(token) {
  const user = await github("/user", "GET", null, token);
  return user.login;
}

async function sendToClaude(text, withPlan) {
  const body = "@claude " + text + "\n\n" + CHAT.stateMark + "\n\n```\n" + await pageState(withPlan) + "\n```\n</details>\n";
  const issue = chatIssue();
  if (issue) {
    await github("/repos/" + CHAT.repo + "/issues/" + issue + "/comments", "POST", { body: body });
  } else {
    const title = "Chat: " + text.replace(/\s+/g, " ").slice(0, 70) + (text.length > 70 ? "..." : "");
    const created = await github("/repos/" + CHAT.repo + "/issues", "POST", { title: title, body: body });
    setChatIssue(created.number);
  }
}

// The chat so far: Andrew's messages and Claude's replies, oldest first.
// Comments from anyone else on the issue are left out.
async function loadChat(issue) {
  const opened = await github("/repos/" + CHAT.repo + "/issues/" + issue);
  // GitHub gives at most 100 comments a page: read the last page, so the
  // newest reply is always there (a very long chat shows its latest part).
  const lastPage = Math.max(1, Math.ceil((opened.comments || 0) / 100));
  const comments = await github("/repos/" + CHAT.repo + "/issues/" + issue + "/comments?per_page=100&page=" + lastPage);
  const messages = [];
  for (const item of [opened].concat(comments)) {
    const login = item.user ? item.user.login : "";
    if (login === CHAT.owner) messages.push({ from: "you", text: ownWords(item.body || "") });
    // (Claude answers through the repository's own workflow. Another app's
    // comment isn't Claude's, and any app can call itself a bot.)
    else if (login === CHAT.claude && item.user.type === "Bot") messages.push({ from: "claude", text: item.body || "" });
  }
  return { messages: messages, url: opened.html_url, page: lastPage };
}

// Andrew's message without the "@claude" in front and the page state after.
function ownWords(body) {
  const cut = body.indexOf(CHAT.stateMark);
  return (cut < 0 ? body : body.slice(0, cut)).replace(/^\s*@claude\s*/i, "").trim();
}

// The shared plan that's still in the address, for "Attach my plan". When the
// site knows the programs, it opens the plan and takes it out of the address
// itself (openPlan). With a program it doesn't know, whatever a stranger wrote
// in the link stays there, so then it's left out.
function sharedPlanInAddress() {
  const asked = readHash();
  const known = asked.stems.length > 0 && asked.stems.every(s => majors.some(m => stem(m.file) === s));
  return known && /^[\w-]+$/.test(asked.shared || "") ? "/" + asked.shared : "";
}

// What the page looked like when he sent the message.
async function pageState(withPlan) {
  // The site's own names (app.js, plan-grid.js, campus.js). "typeof" keeps
  // this working if one of them is ever renamed.
  const view = typeof currentView !== "undefined" ? currentView : "none";
  const programs = typeof currentPrograms !== "undefined" ? currentPrograms : [];
  const course = view === "plan" ? (typeof planSelected !== "undefined" ? planSelected : null)
                                 : (typeof selected !== "undefined" ? selected : null);
  // (Only a course or list card the site knows: a plan from a link can name anything.)
  const known = nodesById[course] || (graph && graph.pools.find(p => p.id === course)) || {};
  const errors = window.stepwiseErrors || [];
  const lines = [
    "Page: " + location.origin + location.pathname + knownHash() + (withPlan ? sharedPlanInAddress() : ""),
    "Campus: " + (typeof CAMPUS !== "undefined" && CAMPUS ? CAMPUS : "none (the campus screen)"),
    "View: " + view,
    "Programs: " + (programs.length ? programs.map(p => p.name + " (" + p.file + ")").join(", ") : "none"),
    "Selected course: " + (!course ? "none" : known.id || "one that isn't in this program"),
    "Window: " + window.innerWidth + " x " + window.innerHeight,
    "Browser: " + navigator.userAgent,
    "Script errors: " + (errors.length ? "\n  " + errors.join("\n  ") : "none"),
  ];
  if (withPlan && programs.length && typeof packPlanShort === "function" && typeof planHashFor === "function") {
    lines.push("Plan link: " + location.href.split("#")[0].split("?")[0] + planHashFor(programs) + "/" + await packPlanShort());
  }
  return lines.join("\n").replace(/```/g, "'''");
}

// ---------------------------------------------------------------------------
// 4. Showing replies: GitHub's text as plain words, links and code
// ---------------------------------------------------------------------------

// Claude's replies are GitHub Markdown with some HTML in it. Every tag is
// dropped and the rest escaped first, so nothing in a reply can run here;
// then links (https only), **bold**, `code`, code blocks and checkboxes.
function replyHtml(markdown) {
  const plain = markdown.replace(/<[^>]*>/g, "").replace(/\r/g, "");
  const out = [];
  let inCode = false;
  for (const line of plain.split("\n")) {
    if (/^\s*```/.test(line)) {
      out.push(inCode ? "</pre>" : "<pre>");
      inCode = !inCode;
      continue;
    }
    if (inCode) {
      out.push(escapeHtml(line) + "\n");
      continue;
    }
    let html = escapeHtml(line)
      .replace(/^(\s*)[-*] \[[xX]\] /, "$1✓ ")
      .replace(/^(\s*)[-*] \[ \] /, "$1○ ")
      .replace(/^#{1,6} (.*)$/, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[([^\]]+)\]\((https:\/\/[^\s)"]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    out.push(html + "\n");
  }
  if (inCode) out.push("</pre>");
  return out.join("").trim();
}

function isWorking(text) {
  return /Claude Code is working/i.test(text);
}

function isFinished(text) {
  return /Claude finished|Claude encountered an error/i.test(text);
}

// ---------------------------------------------------------------------------
// 5. The box
// ---------------------------------------------------------------------------

function chatEl(id) {
  return document.getElementById(id);
}

function buildChatBox() {
  const css = document.createElement("link");
  css.rel = "stylesheet";
  css.href = "claude-chat.css";
  document.head.appendChild(css);

  const open = document.createElement("button");
  open.type = "button";
  open.id = "claude-chat-open";
  open.className = "claude-chat-open";
  open.textContent = "Claude";
  open.setAttribute("aria-controls", "claude-chat");
  open.setAttribute("aria-expanded", "false");
  open.addEventListener("click", () => showChatBox(chatEl("claude-chat").hidden));
  document.body.appendChild(open);

  const box = document.createElement("section");
  box.id = "claude-chat";
  box.className = "claude-chat";
  box.hidden = true;
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-labelledby", "claude-chat-title");
  box.innerHTML =
    '<div class="claude-chat-head">' +
      '<h2 id="claude-chat-title">Claude</h2>' +
      '<button type="button" class="text-button" id="claude-chat-new">New chat</button>' +
      '<button type="button" class="text-button" id="claude-chat-lock">Lock</button>' +
      '<button type="button" class="text-button" id="claude-chat-close">Close</button>' +
    '</div>' +
    // First visit on this device: the token and a password.
    '<form id="claude-chat-setup" class="claude-chat-form" hidden>' +
      '<p>Only Andrew can use this. Make a GitHub fine-grained token with access to only the ' +
      '<code>ucsb-prereq-map</code> repository and the permission <strong>Issues: Read and write</strong> ' +
      '(<a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">make a token</a>). ' +
      'Paste it here and choose a password. The token stays on this device, locked with the password.</p>' +
      '<label for="claude-chat-token">GitHub token</label>' +
      '<input id="claude-chat-token" type="password" autocomplete="off" spellcheck="false" required>' +
      '<label for="claude-chat-new-password">Password for this device</label>' +
      '<input id="claude-chat-new-password" type="password" autocomplete="new-password" minlength="12" required>' +
      '<button type="submit" class="main-button">Save</button>' +
    '</form>' +
    // Later visits: the password.
    '<form id="claude-chat-unlock" class="claude-chat-form" hidden>' +
      '<label for="claude-chat-password">Password</label>' +
      '<input id="claude-chat-password" type="password" autocomplete="current-password" required>' +
      '<button type="submit" class="main-button">Unlock</button>' +
      '<button type="button" class="text-button" id="claude-chat-forget">Forget this device</button>' +
    '</form>' +
    // The chat.
    '<div id="claude-chat-talk" hidden>' +
      '<ol id="claude-chat-messages" class="claude-chat-messages"></ol>' +
      '<p id="claude-chat-status" class="note"></p>' +
      '<form id="claude-chat-send" class="claude-chat-form">' +
        '<label for="claude-chat-text">Message</label>' +
        '<textarea id="claude-chat-text" rows="3" placeholder="What should change on this page?"></textarea>' +
        '<label class="claude-chat-check"><input type="checkbox" id="claude-chat-plan"> Attach my plan</label>' +
        '<div class="claude-chat-buttons">' +
          '<button type="button" class="text-button" id="claude-chat-speak" hidden>Speak</button>' +
          '<button type="submit" class="main-button" id="claude-chat-submit">Send</button>' +
        '</div>' +
        '<p class="note">Chats are public issues on the repository. Ctrl+Enter sends.</p>' +
      '</form>' +
    '</div>' +
    '<p id="claude-chat-message" class="note"></p>';
  document.body.appendChild(box);

  chatEl("claude-chat-close").addEventListener("click", () => showChatBox(false));
  chatEl("claude-chat-lock").addEventListener("click", lockChat);
  chatEl("claude-chat-new").addEventListener("click", newChat);
  // Forgetting can't be undone, so the button is held to confirm (motion.js).
  if (typeof holdToConfirm === "function") holdToConfirm(chatEl("claude-chat-forget"), forgetDevice);
  else chatEl("claude-chat-forget").addEventListener("click", function () {
    if (confirm("Remove the locked token and the open chat from this device? The chats stay on GitHub.")) forgetDevice();
  });
  chatEl("claude-chat-setup").addEventListener("submit", setUpChat);
  chatEl("claude-chat-unlock").addEventListener("submit", unlockChat);
  chatEl("claude-chat-send").addEventListener("submit", sendMessage);
  chatEl("claude-chat-text").addEventListener("keydown", function (event) {
    if (chatListening && event.key.length === 1) stopListening();
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      chatEl("claude-chat-send").requestSubmit();
    }
  });
  box.addEventListener("keydown", function (event) {
    if (event.key === "Escape") showChatBox(false);
  });
  if (speechRecognizer()) {
    chatEl("claude-chat-speak").hidden = false;
    chatEl("claude-chat-speak").addEventListener("click", toggleSpeech);
  }
}

function showChatBox(show) {
  chatEl("claude-chat").hidden = !show;
  chatEl("claude-chat-open").setAttribute("aria-expanded", show ? "true" : "false");
  if (show) {
    chatEl("claude-chat-open").textContent = "Claude";
    const field = ["claude-chat-text", "claude-chat-password", "claude-chat-token"]
      .map(chatEl).find(input => input && !input.closest("[hidden]"));
    if (field) field.focus();
  } else {
    chatEl("claude-chat-open").focus();
  }
}

// Which part of the box shows: setup, unlock or the chat.
function showChatPart(part) {
  chatEl("claude-chat-setup").hidden = part !== "setup";
  chatEl("claude-chat-unlock").hidden = part !== "unlock";
  chatEl("claude-chat-talk").hidden = part !== "talk";
  chatEl("claude-chat-lock").hidden = part !== "talk";
  chatEl("claude-chat-new").hidden = part !== "talk";
}

function chatSay(text) {
  chatEl("claude-chat-message").textContent = text;
  if (text && typeof announce === "function") announce(text);
}

// ---------------------------------------------------------------------------
// 6. Setting up, unlocking, locking
// ---------------------------------------------------------------------------

// A classic token ("ghp_") opens every repository he has. The fine-grained
// kind can be limited to the issues of this one.
function isNarrowToken(token) {
  return token.startsWith("github_pat_");
}

async function setUpChat(event) {
  event.preventDefault();
  const token = chatEl("claude-chat-token").value.trim();
  const password = chatEl("claude-chat-new-password").value;
  if (!isNarrowToken(token)) {
    return chatSay("That isn't a fine-grained token (they start with github_pat_), so it wasn't saved. See docs/claude-chat.md.");
  }
  if (password.length < 12) return chatSay("Choose a password of at least 12 characters (a few words is easiest).");
  chatSay("Checking the token with GitHub...");
  let login = null;
  try {
    login = await tokenOwner(token);
  } catch (error) {
    return chatSay("GitHub didn't accept that token (" + error.message + ").");
  }
  if (login !== CHAT.owner) return chatSay("That token isn't Andrew's, so it wasn't saved.");
  const saved = await lockToken(token, password);
  saved.issue = null;
  saveChat(saved);
  chatEl("claude-chat-token").value = "";
  chatEl("claude-chat-new-password").value = "";
  rememberUnlocked(token);
  chatSay("Saved. The token is locked with your password on this device.");
  openChat();
}

async function unlockChat(event) {
  event.preventDefault();
  const saved = chatSaved();
  const token = saved ? await unlockToken(saved, chatEl("claude-chat-password").value) : null;
  chatEl("claude-chat-password").value = "";
  if (!token) return chatSay("Wrong password.");
  if (!isNarrowToken(token)) return chatSay("This device has a token that opens every repository. Press \"Forget this device\" and set it up with a fine-grained one.");
  rememberUnlocked(token);
  chatSay("");
  openChat();
}

function lockChat() {
  rememberUnlocked(null);
  stopListening();
  clearTimeout(chatPollTimer);
  showChatPart("unlock");
  chatSay("Locked.");
  chatEl("claude-chat-password").focus();
}

function forgetDevice() {
  chatKept = null;
  try { localStorage.removeItem(CHAT.saveKey); } catch (error) { /* nothing saved */ }
  rememberUnlocked(null);
  clearTimeout(chatPollTimer);
  showChatPart("setup");
  chatSay("Forgotten. This device no longer has the token.");
}

function newChat() {
  setChatIssue(null);
  chatSentCount = 0;
  chatWaitingSince = 0;
  clearTimeout(chatPollTimer);
  chatEl("claude-chat-messages").innerHTML = "";
  chatEl("claude-chat-status").textContent = "A new chat starts with your next message.";
  chatEl("claude-chat-text").focus();
}

// ---------------------------------------------------------------------------
// 7. Talking
// ---------------------------------------------------------------------------

function openChat() {
  showChatPart("talk");
  chatEl("claude-chat-text").focus();
  if (chatIssue()) refreshChat();
  else chatEl("claude-chat-status").textContent = "Your first message starts a chat.";
}

async function sendMessage(event) {
  event.preventDefault();
  const text = chatEl("claude-chat-text").value.trim();
  if (!text) return chatSay("Type or say a message first.");
  stopListening();
  chatEl("claude-chat-submit").disabled = true;
  chatSay("Sending...");
  try {
    await sendToClaude(text, chatEl("claude-chat-plan").checked);
  } catch (error) {
    chatEl("claude-chat-submit").disabled = false;
    if (error.status === 401) return chatSay("GitHub refused the token. It may have expired: use Forget this device, then set it up again.");
    return chatSay("Not sent: " + error.message + ". Your message is still in the box.");
  }
  chatEl("claude-chat-submit").disabled = false;
  chatEl("claude-chat-text").value = "";
  chatEl("claude-chat-plan").checked = false;
  chatSay("Sent.");
  chatSentCount = chatSentCount + 1;
  chatWaitingSince = Date.now();
  refreshChat();
}

// Reads the chat again and draws it; keeps looking while Claude hasn't
// finished answering the last message.
async function refreshChat() {
  clearTimeout(chatPollTimer);
  const issue = chatIssue();
  if (!issue || !chatToken) return;
  let chat;
  try {
    chat = await loadChat(issue);
  } catch (error) {
    if (chatIssue() !== issue) return;
    if (error.status === 401) {
      chatEl("claude-chat-status").textContent = "GitHub refused the token. It may have expired: use Forget this device, then set it up again.";
      return;
    }
    chatEl("claude-chat-status").textContent = "Couldn't read the chat (" + error.message + "). Trying again soon.";
    chatPollTimer = setTimeout(refreshChat, CHAT.pollMs);
    return;
  }
  if (chatIssue() !== issue) return;     // "New chat" was pressed meanwhile
  drawMessages(chat.messages);
  // GitHub can list a new comment a moment after it's made. Until his last
  // message is in the list, Claude's earlier reply isn't the answer to it.
  const mine = chat.messages.filter(m => m.from === "you").length;
  // (Only the last page of a long chat is read, so on a new page the count starts again.)
  if (mine > chatSentCount || chat.page !== chatPage) chatSentCount = mine;
  chatPage = chat.page;
  const notListedYet = mine < chatSentCount;
  const last = chat.messages[chat.messages.length - 1];
  const status = chatEl("claude-chat-status");
  let waiting = false;
  if (!last) {
    status.textContent = "";
  } else if (last.from === "you" || notListedYet) {
    status.textContent = "Waiting for Claude to start. That takes a minute or two.";
    waiting = true;
  } else if (isWorking(last.text) && !isFinished(last.text)) {
    status.innerHTML = 'Claude is working on it (<a href="https://github.com/' + CHAT.repo +
      '/actions/workflows/claude.yml" target="_blank" rel="noopener">see the run</a>).';
    waiting = true;
  } else {
    status.innerHTML = '<a href="' + escapeHtml(chat.url) + '" target="_blank" rel="noopener">Open this chat on GitHub</a>';
    chatEl("claude-chat-message").textContent = "";     // "Sent." is old news now
    chatWaitingSince = 0;
  }
  if (last && last.from === "claude" && last.text !== chatSeenReply) {
    if (chatSeenReply && chatEl("claude-chat").hidden) chatEl("claude-chat-open").textContent = "Claude (new reply)";
    chatSeenReply = last.text;
  }
  if (waiting) {
    if (!chatWaitingSince) chatWaitingSince = Date.now();
    if (Date.now() - chatWaitingSince > CHAT.giveUpMs) {
      status.innerHTML = 'No answer yet. Check the <a href="https://github.com/' + CHAT.repo +
        '/actions/workflows/claude.yml" target="_blank" rel="noopener">Claude workflow runs</a>.';
      return;
    }
    chatPollTimer = setTimeout(refreshChat, CHAT.pollMs);
  }
}

function drawMessages(messages) {
  const list = chatEl("claude-chat-messages");
  const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
  list.innerHTML = messages.map(m =>
    '<li class="claude-chat-' + m.from + '"><span class="claude-chat-who">' + (m.from === "you" ? "You" : "Claude") + "</span>" +
    '<div class="claude-chat-words">' + (m.from === "you" ? escapeHtml(m.text) : replyHtml(m.text)) + "</div></li>").join("");
  if (atBottom || chatWaitingSince) list.scrollTop = list.scrollHeight;
}

// ---------------------------------------------------------------------------
// 8. Voice
// ---------------------------------------------------------------------------

function speechRecognizer() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function toggleSpeech() {
  if (chatListening) return stopListening();
  const Recognizer = speechRecognizer();
  const recognizer = new Recognizer();
  recognizer.continuous = true;
  recognizer.interimResults = true;
  recognizer.lang = navigator.language || "en-US";
  const box = chatEl("claude-chat-text");
  const before = box.value.trim() ? box.value.trim() + " " : "";
  let heard = "";        // finished phrases
  recognizer.onresult = function (event) {
    let guess = "";      // the phrase still being heard
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) heard += event.results[i][0].transcript;
      else guess += event.results[i][0].transcript;
    }
    box.value = before + heard + guess;
  };
  recognizer.onerror = function (event) {
    chatSay(event.error === "not-allowed" ? "The browser blocked the microphone." : "Voice stopped (" + event.error + ").");
  };
  recognizer.onend = function () {
    chatListening = null;
    chatEl("claude-chat-speak").textContent = "Speak";
    chatEl("claude-chat-speak").setAttribute("aria-pressed", "false");
  };
  recognizer.start();
  chatListening = recognizer;
  chatEl("claude-chat-speak").textContent = "Stop";
  chatEl("claude-chat-speak").setAttribute("aria-pressed", "true");
  chatSay("Listening.");
}

function stopListening() {
  if (chatListening) chatListening.stop();
}

// ---------------------------------------------------------------------------
// 9. Start
// ---------------------------------------------------------------------------

function startChat() {
  buildChatBox();
  const saved = chatSaved();
  const token = saved ? unlockedBefore() : null;
  if (!saved) {
    showChatPart("setup");
  } else if (token) {
    chatToken = token;
    openChat();
  } else {
    showChatPart("unlock");
  }
  if (/[?&]claude\b/.test(location.search)) showChatBox(true);
}

startChat();
