"use strict";
const $ = id => document.getElementById(id);
const labels = { verified: "Verified", open: "Open goal", rejected: "Rejected", invalid: "Invalid", draft: "Unchecked" };
let tasks, key, busy = false, result = null;
const drafts = {}, historyByTask = {};
function node(tag, text, className = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  return el;
}
function values() {
  return {task: key, implementation: $("implementation").value, proof: $("proof").value};
}
function controls() {
  for (const el of document.querySelectorAll("main button, input, textarea, select")) el.disabled = busy;
  $("run").disabled = busy || !$("model").value || result?.status === "verified";
  $("download").disabled = busy || result?.status !== "verified";
  $("source").disabled = busy || !result;
  $("model").disabled = busy || !$("model").value;
  $("postEntry").disabled = busy || key !== "ledger" || result?.status !== "verified";
}
function display(data) {
  result = data;
  const state = $("state");
  state.replaceChildren();
  const status = data?.status || "draft";
  $("status").textContent = labels[status];
  $("status").className = "badge " + status;
  $("meta").textContent = "AnTT · No cache";
  if (key === "ledger") {
    $("ledgerNote").textContent = status === "verified"
      ? "Entries use AnTT to evaluate the checked functions. Balances reset on reload."
      : "Posting paused. Run the proof agent below or load the example to verify the transfer.";
  }
  if (!data) {
    state.append(node("p", "Check the edited expressions or run the agent to get a new verdict."));
    controls();
    return;
  }
  $("implementation").value = data.implementation;
  $("proof").value = data.proof;
  $("meta").textContent += " · " + data.ms + " ms · " + data.steps.toLocaleString() + " kernel steps";
  if (status === "verified") {
    state.append(node("div", "Contract satisfied", "small"));
    const claims = key === "ledger" ? [
      "Deposits add the exact amount.",
      "Withdrawals and transfers decline when funds are short. Balances stay unchanged.",
      "Approved transfers debit and credit the same requested amount.",
      "Every transfer preserves the combined balance."
    ] : [tasks[key].contract];
    for (const claim of claims) state.append(node("code", "✓  " + claim, "success"));
    state.append(node("p", "All " + data.checked.length + " declarations passed the kernel check. No open goals or added axioms."));
  }
  for (const goal of data.goals) {
    if (goal.context.length) state.append(node("div", "Context", "small"), node("code", goal.context.join("\n")));
    state.append(node("div", "Goal", "small"), node("code", "⊢ " + goal.target, "goal"));
  }
  if (data.errors.length) state.append(node("div", "Checker feedback", "small"));
  for (const error of data.errors) state.append(node("code", error));
  state.append(node("div", "Kernel checked", "small"), node("p", data.checked.join("  ·  ") || "No declarations"));
  controls();
}
function renderHistory() {
  const history = historyByTask[key];
  $("history").replaceChildren();
  $("count").textContent = history.length;
  history.forEach(({who, data, error}, i) => {
    const row = node(data ? "button" : "div", "", "row");
    const status = data?.status || "invalid";
    row.append(node("span", String(history.length - i).padStart(2, "0")), node("span", who));
    if (data) {
      row.append(node("code", data.implementation), node("code", data.proof), node("span", data.ms + " ms", "time"));
      row.title = "Restore and recheck " + data.implementation + " · " + data.proof;
      row.onclick = () => { display(data); manual("Restored"); };
    } else {
      row.append(node("span", error, "reason"));
      row.title = error;
    }
    row.append(node("span", labels[status], "badge " + status));
    $("history").append(row);
  });
}
function record(who, data, error) {
  historyByTask[key].unshift({who, data, error});
  if (data) display(data);
  renderHistory();
  controls();
}
async function post(endpoint, params) {
  const res = await fetch("/api/" + endpoint, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(params)});
  if (!res.ok) throw new Error((await res.json()).message || "Request failed.");
  return res;
}
async function perform(action) {
  if (busy) return;
  busy = true;
  controls();
  $("message").textContent = "";
  try { await action(); }
  catch (e) { $("message").textContent = e.message; }
  finally {
    busy = false;
    $("runLabel").textContent = "Run agent";
    controls();
  }
}
function manual(who = "Manual") {
  return perform(async () => {
    display(null);
    $("status").textContent = "Checking…";
    try {
      const data = await (await post("check", values())).json();
      if (who) record(who, data);
      else display(data);
    } catch (e) {
      display(null);
      $("state").replaceChildren(node("p", e.message));
    }
  });
}
function selectTask(id, reset = false) {
  if (key) drafts[key] = values();
  key = id;
  const task = tasks[id];
  const draft = reset ? null : drafts[id];
  $("ledger").hidden = id !== "ledger";
  $("example").hidden = !task.example;
  $("resetText").textContent = task.example ? "Start challenge" : "Reset";
  const example = !reset && !draft && task.example;
  for (const button of $("tasks").children) button.setAttribute("aria-pressed", button.dataset.id === id);
  $("title").textContent = task.title;
  $("description").textContent = task.description;
  $("signature").textContent = task.name + " : " + "ℕ → ".repeat(task.args.split(" ").length) + task.result_type;
  $("name").textContent = task.name;
  $("prefix").textContent = task.name + " " + task.args + " =";
  $("claim").textContent = "correct : (" + task.args + " : ℕ) →";
  $("contract").textContent = task.contract;
  $("proofPrefix").textContent = "correct " + task.args + " =";
  $("implementation").value = example ? example[0] : draft?.implementation ?? task.starter;
  $("proof").value = example ? example[1] : draft?.proof ?? "?goal";
  renderHistory();
  manual(reset ? "Reset" : draft ? null : example ? "Example" : "Starter");
}

// Keep decimal cents exact across JSON and the browser. Only AnTT updates a balance.
let balances;
function dollars(cents) {
  const value = BigInt(cents);
  return "$" + (value / 100n).toLocaleString("en-US") + "." + String(value % 100n).padStart(2, "0");
}
function showBalances() {
  balances.forEach((b, i) => { $("balance" + i).textContent = dollars(b); });
  $("total").textContent = dollars(BigInt(balances[0]) + BigInt(balances[1]));
}
function clearEntries() {
  balances = ["12050", "3000"];
  $("entries").replaceChildren();
  showBalances();
  if (result?.status === "verified") $("ledgerNote").textContent = "Practice balances reset.";
}
async function postEntry() {
  const [whole, fraction = ""] = $("amount").value.split(".");
  const amount = String(BigInt(whole + fraction.padEnd(2, "0")));
  const index = Number($("account").value);
  const operation = $("operation").value;
  const label = $("operation").selectedOptions[0].text + " · " + $("account").selectedOptions[0].text;
  $("ledgerNote").textContent = "Checking and evaluating in AnTT…";
  try {
    const response = await post("entry", {...values(), operation, balance: balances[index],
      other: balances[1 - index], amount});
    const entry = await response.json();
    balances[index] = entry.balance;
    balances[1 - index] = entry.other;
    showBalances();
    const row = node("div", "", "transaction");
    row.append(node("span", label), node("strong", dollars(amount)),
      node("span", entry.accepted ? "Posted" : "Insufficient funds", "badge " + (entry.accepted ? "verified" : "rejected")),
      node("span", "Total " + $("total").textContent));
    $("entries").prepend(row);
    $("ledgerNote").textContent = entry.accepted
      ? (operation === "transfer" ? "Transfer posted. Combined balance unchanged." : "Entry posted.")
      : "Insufficient funds. Both balances are unchanged.";
  } catch (e) {
    $("ledgerNote").textContent = e.message;
  }
}
async function runAgent() {
  const model = $("model").value, tries = Number($("tries").value);
  const res = await post("run", {...values(), model, tries});
  let pending = "", finished = false;
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  while (true) {
    const {done, value} = await reader.read();
    if (done) break;
    pending += value;
    const lines = pending.split("\n");
    pending = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.type === "error") throw new Error(event.message);
      if (event.type === "progress") {
        $("runLabel").textContent = "Working…";
        $("message").textContent = model + " · Attempt " + event.attempt + " of " + tries;
      }
      if (event.type === "invalid") record(model, null, event.message);
      if (event.type === "check") record(model, event.result);
      if (event.type === "done") finished = true;
    }
  }
  if (!finished) throw new Error("Connection lost. The agent did not finish.");
  $("message").textContent = result?.status === "verified" ? "AnTT verified the agent’s solution." :
    "Attempt limit reached. Review the history, edit an expression or try a different model.";
}
async function download() {
  const res = await post("download", values());
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await res.blob());
  link.download = key + "-proof.zip";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
function showDialog(source) {
  $("guide").hidden = source;
  $("full").hidden = !source;
  if (source) $("fullText").textContent = result.source;
  $("dialog").showModal();
}
async function loadModels() {
  const data = await (await fetch("/api/models")).json();
  if (data.models.length) {
    for (const m of data.models) $("model").add(new Option(m, m, false, m === data.default));
    $("service").textContent = "Ollama connected";
    $("service").classList.add("ready");
  } else {
    $("model").add(new Option("No local model", ""));
    $("service").textContent = "Ollama unavailable";
    $("service").title = data.error || "Install a local model and reload.";
  }
  for (let n = 1; n <= (data.limit || 5); n++) $("tries").add(new Option(n + (n === 1 ? " attempt" : " attempts"), n, false, n === 3));
  controls();
}
async function init() {
  tasks = await (await fetch("/api/tasks")).json();
  Object.entries(tasks).forEach(([id, task], index) => {
    const button = node("button", task.title);
    button.prepend(node("span", String(index + 1).padStart(2,"0")));
    button.dataset.id = id;
    button.onclick = () => { history.replaceState(null, "", "#" + id); selectTask(id); };
    $("tasks").append(button);
    historyByTask[id] = [];
  });
  for (const el of document.querySelectorAll("#code input, #code textarea")) {
    el.oninput = () => { display(null); $("message").textContent = ""; };
    el.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); manual(); } };
  }
  $("reset").onclick = () => selectTask(key, true);
  $("example").onclick = () => {
    [$("implementation").value, $("proof").value] = tasks[key].example;
    manual("Example");
  };
  $("clear").onclick = clearEntries;
  $("operation").onchange = () => {
    const transfer = $("operation").value === "transfer";
    $("account").options[0].text = transfer ? "Ines → Tomas" : "Ines";
    $("account").options[1].text = transfer ? "Tomas → Ines" : "Tomas";
  };
  $("entryForm").onsubmit = e => {
    e.preventDefault();
    if (!$("postEntry").disabled) perform(postEntry);
  };
  $("check").onclick = () => manual();
  $("run").onclick = () => perform(runAgent);
  $("download").onclick = () => perform(download);
  $("source").onclick = () => showDialog(true);
  $("help").onclick = () => showDialog(false);
  clearEntries();
  const hash = location.hash.slice(1);
  selectTask(Object.hasOwn(tasks, hash) ? hash : Object.keys(tasks)[0]);
  await loadModels();
}
init().catch(e => { $("message").textContent = e.message; });
