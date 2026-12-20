"use strict";
const $ = id => document.getElementById(id);
const preset = {
  mixed: [[1,1,5000],[2,0,2525],[2,0,2525],[1,1,5000],[2,0,2526]],
  lost: [[1,0,2525],[1,0,2525]],
  late: [[1,1,5000],[2,0,2525],[1,1,5000]],
  conflict: [[1,0,2525],[1,0,2526]]
};
let busy = false;
const money = cents => "$" + (cents / 100).toFixed(2);
function el(tag, text = "", css = "") {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = css;
  return item;
}
function controls() {
  const rows = [...$("queue").children];
  for (const item of document.querySelectorAll("button, input, select")) item.disabled = busy;
  $("attack").disabled = busy || !$("model").value;
  $("model").disabled = busy || !$("model").value;
  $("add").disabled = busy || rows.length >= 16;
  $("batch").disabled = busy || rows.length > 8;
  rows.forEach((row, i) => {
    const [up, retry, remove] = row.querySelectorAll("button");
    up.disabled = busy || i === 0;
    retry.disabled = busy || rows.length >= 16;
    remove.disabled = busy || rows.length === 1;
    row.firstChild.textContent = i + 1;
  });
  $("count").textContent = rows.length + " / 16";
}
function invalidate() {
  $("scenario").value = "custom";
  $("verified").textContent = "Edited";
  $("verified").className = "badge";
  for (const id of ["balances","timeline","findings","score","agentNote"]) $(id).replaceChildren();
  $("notice").textContent = "Replay the edited queue to see updated balances and findings.";
  controls();
}
function readQueue() {
  return [...$("queue").children].map(row => {
    const [id, side, amount] = row.querySelectorAll("input, select");
    if (!/^[1-9][0-9]{0,5}$/.test(id.value) || !/^[0-9]{1,6}([.][0-9]{1,2})?$/.test(amount.value))
      throw new Error("Enter a positive ID up to 999999 and dollars with at most two decimal places.");
    const [whole, part = ""] = amount.value.split(".");
    return {id:Number(id.value), side:Number(side.value), cents:Number(whole + part.padEnd(2, "0"))};
  });
}
function addRow(q) {
  const row = el("div", "", "delivery");
  row.append(el("span"));
  function field(name, input) {
    const label = el("label");
    label.append(el("span", name), input);
    input.setAttribute("aria-label", name);
    row.append(label);
  }
  const id = el("input"), direction = el("select"), amount = el("input");
  id.inputMode = "numeric";
  id.value = q.id;
  direction.add(new Option("Ines → Tomas", "0"));
  direction.add(new Option("Tomas → Ines", "1"));
  direction.value = q.side;
  amount.inputMode = "decimal";
  amount.value = money(q.cents).slice(1);
  field("ID", id);
  field("Direction", direction);
  field("Amount ($)", amount);
  const buttons = el("div", "", "buttons");
  function action(text, hint, change) {
    const button = el("button", text);
    button.title = hint;
    button.setAttribute("aria-label", hint);
    button.onclick = () => {
      try { change(); invalidate(); }
      catch (error) { $("notice").textContent = error.message; }
    };
    buttons.append(button);
  }
  action("↑", "Move earlier", () => row.previousElementSibling.before(row));
  action("Retry", "Append identical retry", () => addRow(readQueue()[[...$("queue").children].indexOf(row)]));
  action("×", "Remove delivery", () => row.remove());
  row.append(buttons);
  $("queue").append(row);
}
function load(requests) {
  $("queue").replaceChildren();
  requests.forEach(addRow);
  controls();
}
function show(data) {
  const {requests, rows, outcomes, controls: faults, opening} = data;
  const last = rows.at(-1);
  $("verified").className = "badge verified";
  $("verified").textContent = "AnTT checked";
  $("balances").replaceChildren();
  for (const [label, cents] of [["Ines",last[0]],["Tomas",last[1]],["Combined",last[0]+last[1]]]) {
    const block = el("div", label);
    block.append(el("strong", money(cents)));
    $("balances").append(block);
  }
  $("timeline").replaceChildren();
  function line(...items) {
    const row = el("div","","event");
    for (const x of items) row.append(typeof x === "string" ? el("span", x) : x);
    $("timeline").append(row);
  }
  line("#", "Request", "Response", "Ines", "Tomas");
  line("–", "Opening", "–", money(opening[0]), money(opening[1]));
  const seen = new Set();
  rows.forEach(([a,b,code], i) => {
    const id = requests[i].id;
    const again = seen.has(id) && code !== 2;
    line(String(i+1), "ID " + id, el("span", (again ? "↻ " : "") + outcomes[code],
      "badge " + ["open","verified","rejected"][code]), money(a), money(b));
    seen.add(id);
  });
  $("notice").textContent = "↻ marks a repeated response. All " + data.checked +
    " declarations checked. The independent simulator matched every delivery.";
  $("findings").replaceChildren();
  $("score").textContent = faults.filter(f => f.index !== null).length + " / " + faults.length;
  for (const {title, index, observed} of faults) {
    const article = el("article");
    article.append(el("strong", title));
    if (index === null) article.append(el("p","No difference on this queue."));
    else {
      const summary = ([a,b,c]) => outcomes[c] + " · " + money(a) + " / " + money(b);
      article.append(el("p","First difference at delivery " + (index+1), "caught"),
        el("p","AnTT · " + summary(rows[index])), el("p","Faulty · " + summary(observed)));
    }
    $("findings").append(article);
  }
}
async function run(kind) {
  if (busy) return;
  const note = $(kind === "stress" ? "stressNote" : kind === "adversary" ? "agentNote" : "notice");
  busy = true;
  controls();
  try {
    note.textContent = kind === "adversary" ? "Generating and checking local proposals…" : "Replaying…";
    const body = kind === "retry" ? {requests:readQueue()} :
      kind === "adversary" ? {model:$("model").value,target:$("target").value} : {};
    const response = await fetch("/api/"+kind,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.message);
    if (kind === "stress") {
      note.textContent = "Passed · " + data.requests.toLocaleString() + " deliveries. Total held at " +
        money(data.final[0]+data.final[1]) + ". A second delivery of the batch moved no money.";
      return;
    }
    if (kind === "adversary") {
      load(data.requests);
      $("scenario").value = "custom";
      note.textContent = "Counterexample confirmed on attempt " + data.attempts + ". Queue updated.";
    }
    show(data);
  } catch (error) { note.textContent = error.message; }
  finally { busy = false; controls(); }
}
$("queue").oninput = invalidate;
$("scenario").onchange = () => {
  const key = $("scenario").value;
  invalidate();
  $("scenario").value = key;
  load(preset[key].map(([id,side,cents]) => ({id,side,cents})));
  run("retry");
};
$("add").onclick = () => {
  const used = new Set([...$("queue").children].map(row => Number(row.querySelector("input").value)));
  let id = 1;
  while (used.has(id)) id++;
  addRow({id,side:0,cents:1000});
  invalidate();
};
$("batch").onclick = () => {
  try { readQueue().forEach(addRow); invalidate(); }
  catch (error) { $("notice").textContent = error.message; }
};
$("replay").onclick = () => run("retry");
$("stress").onclick = () => run("stress");
$("attack").onclick = () => run("adversary");
$("target").onchange = () => { $("agentNote").textContent = ""; };
$("scenario").value = "mixed";
$("scenario").onchange();
fetch("/api/models").then(r => r.json()).then(data => {
  for (const m of data.models) $("model").add(new Option(m,m,false,m === data.default));
  if (!data.models.length) $("agentNote").textContent = "Start Ollama with a local model and reload.";
  controls();
}).catch(() => { $("agentNote").textContent = "Could not load local models."; });
