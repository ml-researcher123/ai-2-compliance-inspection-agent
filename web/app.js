const $ = id => document.getElementById(id);
const sample = `01    Purpose
This policy describes how the customer support team handles personal information and service records.

02    Account access
All support staff share one password for the customer portal. The shift supervisor manages access for new team members.

03    Record retention
We keep customer records indefinitely. A separate archive contains the original service agreements.

04    Recovery
Backup restore tests are never performed. The operations team maintains a list of available recovery sites.`;

let source = sample;
let documentId = "sample-v1";
let flags = [];
let selected = -1;
let currentRequest;

function element(tag, text, style) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (style) node.className = style;
  return node;
}

function showRules(rules) {
  $("catalog").replaceChildren();
  for (const rule of rules) {
    const row = element("section", "");
    row.append(element("strong", rule.rule_id + " · " + rule.title),
               element("p", rule.severity + " — " + rule.reason));
    row.tabIndex = -1;
    row.id = "rule-" + rule.rule_id;
    $("catalog").append(row);
  }
  $("rulesButton").disabled = false;
  $("rulesButton").onclick = () => openBook();
}

function openBook(ruleId) {
  $("book").showModal();
  if (ruleId) $("rule-" + ruleId).focus();
}

function accepts(flag, rules, chars) {
  const rule = rules.find(r => r.active === true && r.rule_id === flag.rule_id);
  const { start, end } = flag;
  return rule && rule.reason === flag.reason && rule.severity === flag.severity &&
    Number.isInteger(start) && Number.isInteger(end) &&
    start >= 0 && start < end && end <= chars.length &&
    chars.slice(start, end).join("") === flag.passage;
}

// Split at every boundary, so even overlapping findings never duplicate source text.
function highlight(jump = false) {
  const pane = $("source");
  if (!$("show").checked || !flags.length) {
    pane.textContent = source;
    return;
  }
  const chars = Array.from(source);
  const cuts = new Set([0, chars.length]);
  const events = new Map();
  flags.forEach((flag, index) => {
    cuts.add(flag.start).add(flag.end);
    if (!events.has(flag.start)) events.set(flag.start, []);
    events.get(flag.start).push(index);
  });
  const stops = [...cuts].sort((a, b) => a - b);
  const active = new Set();
  const fragment = document.createDocumentFragment();
  for (const [i, start] of stops.slice(0, -1).entries()) {
    for (const n of active) if (flags[n].end === start) active.delete(n);
    for (const n of events.get(start) || []) active.add(n);
    const text = chars.slice(start, stops[i + 1]).join("");
    if (!active.size) {
      fragment.append(text);
      continue;
    }
    const index = active.has(selected) ? selected : active.values().next().value;
    const mark = element("mark", text, flags[index].severity);
    if (index === selected) mark.classList.add("current");
    fragment.append(mark);
  }
  pane.replaceChildren(fragment);
  if (jump) pane.querySelector(".current")?.scrollIntoView({ block: "center" });
}

function selectFlag(index) {
  selected = index;
  $("show").checked = true;
  document.querySelectorAll(".note").forEach((node, i) => {
    node.setAttribute("aria-pressed", String(index === i));
  });
  highlight(true);
}

$("show").onchange = () => highlight();

function drawReport(report) {
  const rules = report.rules.filter(r => r.active === true);
  const chars = Array.from(source);
  flags = report.flags.filter(f => accepts(f, rules, chars));
  const omitted = report.discarded + report.flags.length - flags.length;
  showRules(rules);
  $("model").textContent = "Local · " + report.modelId + " / " + report.promptVersion +
    (report.cached ? " · Cached" : "");
  $("count").textContent = flags.length;
  const messages = [];
  if (report.coverage === "unavailable") messages.push("Analysis unavailable. Check Ollama or review manually.");
  if (report.coverage === "partial") messages.push("Incomplete inspection. Check sections " + report.failed.join(", ") + ".");
  if (omitted) messages.push("Unverified flags removed: " + omitted + ".");
  $("retry").hidden = !messages.length;
  if (!messages.length) messages.push(flags.length
    ? "Select a finding to locate its exact quote."
    : "No flags found. Check the text before deciding.");
  $("feedback").textContent = messages.join(" ");
  $("notes").replaceChildren();
  flags.forEach((flag, index) => {
    const rule = rules.find(r => r.rule_id === flag.rule_id);
    const row = element("div", "", "entry");
    const note = element("button", "", "note");
    note.setAttribute("aria-pressed", "false");
    note.append(
      element("span", flag.severity, "severity " + flag.severity),
      element("strong", rule.title),
      element("span", flag.reason),
      element("small", "Characters " + flag.start + "–" + flag.end + " ↗")
    );
    note.onclick = () => selectFlag(index);
    const link = element("button", flag.rule_id, "link");
    link.setAttribute("aria-label", "View rule " + flag.rule_id);
    link.onclick = () => openBook(flag.rule_id);
    row.append(note, link);
    $("notes").append(row);
  });
  highlight();
}

async function inspect() {
  currentRequest?.abort();
  const request = new AbortController();
  currentRequest = request;
  const timer = setTimeout(() => request.abort("timeout"), 190000);
  flags = [];
  selected = -1;
  highlight();
  $("source").scrollTop = 0;
  $("count").textContent = "";
  $("feedback").textContent = "Checking the document against local rules…";
  $("feedback").setAttribute("aria-busy", "true");
  $("notes").replaceChildren();
  $("stop").hidden = false;
  $("retry").hidden = true;
  $("rulesButton").disabled = true;
  $("model").textContent = "Local inspection · AI-2";
  try {
    const response = await fetch("/api/inspect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ documentId, text: source }),
      signal: request.signal,
    });
    if (response.status === 409) {
      $("feedback").textContent = "Rules changed during inspection. Retry to use the new rules.";
      $("retry").hidden = false;
      return;
    }
    if (!response.ok) throw new Error("Inspection failed");
    const report = await response.json();
    if (request === currentRequest) drawReport(report);
  } catch {
    if (request !== currentRequest) return;
    $("feedback").textContent = request.signal.reason === "stop" ? "Inspection stopped."
      : "Inspection unavailable. Retry or continue with a manual review.";
    $("retry").hidden = false;
  } finally {
    clearTimeout(timer);
    if (request === currentRequest) {
      $("feedback").removeAttribute("aria-busy");
      $("stop").hidden = true;
    }
  }
}

$("stop").onclick = () => currentRequest.abort("stop");
$("retry").onclick = inspect;
$("newButton").onclick = () => $("editor").showModal();
for (const button of document.querySelectorAll(".cancel")) {
  button.onclick = () => button.closest("dialog").close();
}
$("decide").onclick = () => {
  $("decisionText").textContent = $("title").textContent + " · " + $("feedback").textContent;
  $("decision").showModal();
};
for (const [id, decision] of [["approve", "Approved"], ["reject", "Rejected"]]) {
  $(id).onclick = event => {
    if (!event.isTrusted || !$("decision").open) return;
    $("status").textContent = decision;
    $("decision").close();
  };
}

let original = null;
const input = $("input");
const file = $("file");
function error(field, message) {
  $("error").textContent = message;
  input.removeAttribute("aria-invalid");
  file.removeAttribute("aria-invalid");
  if (message) {
    field.setAttribute("aria-invalid", "true");
    field.focus();
  }
}
input.oninput = () => {
  original = null;
  file.value = "";
  error(input, "");
};
file.onchange = async () => {
  const chosen = file.files[0];
  if (!chosen) return;
  $("start").disabled = true;
  try {
    if (!/\.(txt|md)$/i.test(chosen.name) || chosen.size > 400000) {
      return error(file, "Choose a .txt or .md file under 400 KB.");
    }
    const bytes = await chosen.arrayBuffer();
    if (chosen !== file.files[0]) return;
    const text = new TextDecoder("utf-8", {fatal: true}).decode(bytes);
    original = text;
    input.value = text;
    error(file, "");
  } catch {
    error(file, "Choose a readable UTF-8 text file.");
  } finally {
    $("start").disabled = false;
  }
};

$("editor").querySelector("form").onsubmit = event => {
  event.preventDefault();
  if ($("start").disabled || file.hasAttribute("aria-invalid")) return;
  const text = original ?? input.value;
  if (!text.trim() || text.includes("\0") || Array.from(text).length > 100000) {
    return error(input, "Use plain text with 1 to 100,000 characters.");
  }
  documentId = crypto.randomUUID();
  source = text;
  $("title").textContent = file.files[0]?.name || "Pasted document";
  $("meta").textContent = Array.from(text).length.toLocaleString("en") + " characters";
  $("status").textContent = "In review";
  original = null;
  event.target.reset();
  $("editor").close();
  inspect();
};
window.addEventListener("beforeunload", event => {
  if (!input.value) return;
  event.preventDefault();
  event.returnValue = "";
});

// Do not enable script-driven actions until their handlers are installed.
for (const button of document.querySelectorAll("button:disabled")) {
  if (button.onclick) button.disabled = false;
}
$("meta").textContent += " · " + Array.from(source).length + " characters";
inspect();
