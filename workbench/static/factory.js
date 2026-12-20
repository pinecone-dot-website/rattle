"use strict";
const $ = id => document.getElementById(id);
const sample = $("request").value;
const example = {products:[{name:"Water",price:75,stock:2},{name:"Tea",price:125,stock:1}],coins:[25,100]};
let stage = 0, busy = false, review = null, built = null, events = [], state = null;
const money = n => "$" + (n / 100).toFixed(2);
function node(tag, text = "", css = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = css;
  return el;
}
async function post(operation, input) {
  const res = await fetch("/api/factory", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({operation, ...input})});
  if (!res.ok) throw new Error((await res.json()).message || "Operation failed.");
  return operation === "export" ? res.blob() : res.json();
}
function status(text, fail = false) {
  $("status").textContent = text;
  $("status").className = fail ? "error" : "";
}
function controls() {
  for (const el of document.querySelectorAll("button,textarea,select,input")) el.disabled = busy;
  for (const el of document.querySelectorAll(".machine button,#jam")) el.disabled = busy || !built;
  $("model").disabled = busy || stage !== 0 || !$("model").value;
  $("draft").disabled = busy || !$("model").value;
  $("addProduct").disabled = busy || $("products").children.length >= 4;
  for (const el of $("products").querySelectorAll("button")) el.disabled = busy || $("products").children.length <= 1;
  $("probe").disabled = busy || !review?.critique.actions.length;
}
async function perform(message, action) {
  if (busy) return;
  busy = true;
  controls();
  status(message);
  try { await action(); status(""); }
  catch (err) { status(err.message, true); }
  finally { busy = false; controls(); }
}
function showStage(n) {
  stage = n;
  [...$("steps").children].forEach((el, i) => el.classList.toggle("current", i === n));
  ["brief","configuration","built"].forEach((id,i) => $(id).hidden = i !== n);
  controls();
}
function product(p) {
  const row = node("div", "", "product");
  for (const key of ["name","price","stock"]) {
    const input = node("input");
    input.value = p[key];
    input.setAttribute("aria-label",key);
    input.maxLength = key === "name" ? 32 : 4;
    if (key !== "name") input.inputMode = "numeric";
    row.append(input);
  }
  const remove = node("button","×");
  remove.setAttribute("aria-label","Remove product");
  remove.onclick = () => { row.remove(); invalidate(); };
  row.append(remove);
  $("products").append(row);
}
function spec() {
  const integer = value => /^\d+$/.test(value.trim()) ? Number(value) : -1;
  return {
    products:[...$("products").children].map(row => {
      const [name,price,stock] = row.querySelectorAll("input");
      return {name:name.value.trim(), price:integer(price.value), stock:integer(stock.value)};
    }),
    coins:$("coins").value.split(",").map(integer),short:$("short").value,empty:$("empty").value
  };
}
function invalidate() {
  review = null;
  built = null;
  state = null;
  events = [];
  $("jam").checked = false;
  $("reviewed").hidden = true;
  $("review").hidden = false;
  $("attempts").hidden = true;
  $("faultResult").replaceChildren();
  status("");
  draw(stage === 0 ? example : spec());
}
function renderDraft(data) {
  $("products").replaceChildren();
  data.spec.products.forEach(product);
  $("short").value = data.spec.short;
  $("empty").value = data.spec.empty;
  $("coins").value = data.spec.coins.join(", ");
  $("original").textContent = $("request").value;
  $("partial").hidden = !data.partial;
  showStage(1);
  invalidate();
}
function describe(action) {
  const [op, i] = action.split(" ");
  const config = review.spec;
  if (op === "coin") return "Insert " + money(config.coins[i]);
  if (op === "cancel") return "Cancel";
  return (op === "jam" ? "Jam " : "Buy ") + config.products[i].name;
}
function draw(config, display, tray) {
  $("slots").replaceChildren();
  $("coinButtons").replaceChildren();
  $("badge").textContent = built ? "Ready" : stage === 0 ? "Example" : "Preview";
  config.products.forEach((p,i) => {
    const stock = state ? state.stocks[i] : p.stock;
    const slot = node("div","",stock ? "slot" : "slot out");
    const can = node("div","","can");
    can.append(node("b",p.name.slice(0,1).toUpperCase()));
    const buy = node("button",p.name + " · " + money(p.price));
    buy.onclick = () => play(($("jam").checked ? "jam " : "buy ") + i);
    slot.append(can,buy,node("small",stock ? stock+" in stock" : "Sold out"));
    $("slots").append(slot);
  });
  config.coins.slice(0,6).forEach((amount,i) => {
    const coin = node("button",money(amount));
    coin.onclick = () => play("coin "+i);
    $("coinButtons").append(coin);
  });
  $("display").textContent = display || (stage === 0 ? "Awaiting specification" : "Review before building");
  $("tray").textContent = tray || "Collection tray";
  $("credit").textContent = money(state?.credit || 0);
  if (state) {
    $("numbers").replaceChildren();
    for (const [label,value] of [["Inserted",money(state.inserted)],["Returned",money(state.returned)],
        ["Sales",money(state.earned)],["Items",state.sold]]) {
      const block = node("div",label);
      block.append(node("strong",value));
      $("numbers").append(block);
    }
    $("equation").textContent = money(state.inserted)+" in = "+money(state.credit)+" credit + "+
      money(state.returned)+" returned + "+money(state.earned)+" sales";
  }
  controls();
}
function reset() {
  state = built.state;
  events = [];
  $("log").replaceChildren();
  $("jam").checked = false;
  draw(review.spec,"Insert a coin");
}
async function applyAction(action) {
  const next = await post("play",{token:built.token,events:[...events,action]});
  const [op, i] = action.split(" ");
  const back = next.returned - state.returned;
  const sold = next.sold > state.sold;
  const message = op === "coin" ? "Coin accepted" : op === "cancel" ? "Cancelled" :
    op === "jam" ? "Dispenser jammed" : sold ? "Dispensed" : !state.stocks[i] ? "Sold out" : "Insufficient credit";
  const tray = [sold ? review.spec.products[i].name : "",back ? money(back)+" returned" : ""].filter(Boolean).join(" + ");
  state = next;
  events.push(action);
  if (op === "jam") $("jam").checked = false;
  $("log").prepend(node("div",events.length+". "+describe(action)+" · "+message+
    (back ? " · "+money(back)+" returned" : "")+" · "+money(state.credit)+" credit"));
  draw(review.spec,message,tray);
}
const play = action => perform("Evaluating the action in AnTT…", () => applyAction(action));
const context = () => ({model:$("model").value,request:$("request").value});
$("sample").onclick = () => { $("request").value = sample; };
$("draft").onclick = () => perform("Architect is translating your request…",async () => {
  renderDraft(await post("draft",context()));
});
$("configuration").oninput = invalidate;
$("addProduct").onclick = () => { product({name:"New item",price:100,stock:2}); invalidate(); };
$("rewrite").onclick = () => { showStage(0); invalidate(); };
$("review").onclick = () => perform("Reviewing the request against the proposed contract…",async () => {
  review = await post("review",{...context(),spec:spec()});
  $("reviewed").hidden = false;
  $("review").hidden = true;
  $("specSource").textContent = review.source;
  $("concern").textContent = review.critique.concern;
  $("challenge").textContent = review.critique.actions.length ?
    "Proposed test · " + review.critique.actions.map(describe).join(" → ") : "No valid test proposed.";
  $("build").scrollIntoView({block:"nearest"});
});
$("build").onclick = () => perform("Engineer is proposing code and AnTT is checking it…",async () => {
  const result = await post("build",{token:review.token,approved:true,spec:spec()});
  $("attempts").hidden = false;
  $("attemptText").textContent = JSON.stringify(result.attempts,null,2);
  if (!result.verified) throw new Error("No verified build in three attempts. Inspect the checker feedback below.");
  built = result;
  const verdict = result.attempts.at(-1);
  $("verdict").textContent = verdict.checked + " declarations checked without cache. " +
    "Each sale preserves stock accounting. Credit, refunds and sales account for every cent across any finite action history.";
  $("source").textContent = result.source;
  showStage(2);
  reset();
  window.scrollTo(0,0);
});
$("edit").onclick = () => { showStage(1); invalidate(); };
$("reset").onclick = () => { status(""); reset(); };
$("cancel").onclick = () => play("cancel");
$("probe").onclick = () => perform("Replaying the reviewer’s test from the initial state…",async () => {
  reset();
  for (const action of review.critique.actions) await applyAction(action);
});
$("fault").onchange = () => $("faultResult").replaceChildren();
$("break").onclick = () => perform("Checking a modified copy…",async () => {
  const r = await post("break",{token:built.token,fault:$("fault").value});
  $("faultResult").textContent = r.verified ? "Unexpected pass. Review the contract." :
    "Rejected · "+r.failures.join(", ")+"\n"+(r.errors[0] || "No successful kernel verdict.");
});
$("download").onclick = () => perform("Rechecking export…",async () => {
  const file = await post("export",{token:built.token});
  const link = node("a");
  link.href = URL.createObjectURL(file);
  link.download = "vending-proof.zip";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),10000);
});
showStage(0);
invalidate();
fetch("/api/models").then(r => r.json()).then(data => {
  for (const m of data.models) $("model").add(new Option(m,m,false,m === data.default));
  if (!data.models.length) status("Start Ollama with a local model and reload to generate a machine.",true);
  controls();
}).catch(() => status("Cannot reach the local model service.",true));
