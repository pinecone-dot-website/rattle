
// Shared by the staging and live builds. The recorded lab works independently.
;(() => {
  const panel = get("live");
  const kind = panel.dataset.kind;
  const form = get("editor");
  const trace = get("trace");
  let token, verifiedId, controller, readJob, guide;

  function status(text, state = "") {
    get("verdict").dataset.state = state;
    show("verdict", text);
  }
  function reset() {
    verifiedId = null;
    get("download").hidden = true;
    trace.replaceChildren();
    status("");
    guide?.clear();
  }
  form.oninput = reset;

  if (kind === "retry") {
    const list = get("deliveries");
    const rows = () => Array.from(list.children);
    function buttons() {
      reset();
      get("add").disabled = get("repeat").disabled = list.childElementCount >= 16;
      for (const row of rows()) row.querySelector("button").disabled = list.childElementCount === 1;
    }
    function payment({id, side, cents}) {
      const row = get("delivery").content.firstElementChild.cloneNode(true);
      const [number, amount] = row.querySelectorAll("input");
      number.value = id;
      amount.value = cents;
      row.querySelector("select").value = side;
      row.querySelector("button").onclick = () => {
        const focus = row.nextElementSibling || row.previousElementSibling;
        row.remove();
        buttons();
        focus.querySelector("input").focus();
      };
      list.append(row);
      buttons();
      return number;
    }
    readJob = () => ({op:"retry", requests:rows().map(row => {
      const [number, amount] = row.querySelectorAll("input");
      return {id:number.valueAsNumber, side:Number(row.querySelector("select").value), cents:amount.valueAsNumber};
    })});
    get("example").onclick = () => {
      list.replaceChildren();
      data.cases[get("scenario").value].requests.forEach(payment);
    };
    get("repeat").onclick = () => {
      if (form.reportValidity()) payment(readJob().requests.at(-1)).focus();
    };
    get("add").onclick = () => {
      const usedIds = readJob().requests.map(q => q.id);
      let id = 1;
      while (usedIds.includes(id)) id++;
      payment({id, side:0, cents:100}).focus();
    };
  } else if (kind === "factory") {
    const codes = ["coin 0","coin 1","buy 0","buy 1","jam 0","jam 1","cancel"];
    const actions = Array.from(get("actions").children);
    let events = [];
    function update() {
      reset();
      show("history", events.length ? events.map(e => actions[codes.indexOf(e)].textContent).join(" → ") : "No actions yet.");
      get("history").scrollTop = get("history").scrollHeight;
      get("undo").disabled = get("clear").disabled = !events.length;
      for (const button of actions) button.disabled = events.length >= 50;
    }
    actions.forEach((button, i) => { button.onclick = () => { events.push(codes[i]); update(); }; });
    get("undo").onclick = () => { events.pop(); update(); };
    get("clear").onclick = () => { events = []; update(); };
    get("example").onclick = () => {
      const key = get("scenario").value;
      events = data.cases[key].map(state => state.event);
      get("short").value = key === "refund" ? "refund" : "hold";
      update();
    };
    readJob = () => ({op:"vending", short:get("short").value, events});
  } else {
    const task = kind === "playground" ? "capacity" : kind;
    const name = {capacity:"remaining", ledger:"transfer", overflow:"deposit"}[task];
    const proof = get("proof");
    const goal = get("goal");
    let savedProof;
    function updateGoal() {
      const open = proof.value.trim() === "?goal";
      const label = open ? "Restore proof" : "Use ?goal";
      if (goal.textContent === label && get("proof-hint").textContent) return;
      goal.textContent = label;
      show("proof-hint", open
        ? "?goal marks a missing proof. Select “Check with AnTT” to see “Proof unfinished”."
        : "“Use ?goal” replaces the proof with a placeholder. Then select “Check with AnTT” to see what happens.");
    }
    goal.onclick = () => {
      if (proof.value.trim() === "?goal") {
        proof.value = savedProof;
      } else {
        savedProof = proof.value;
        proof.value = "?goal";
      }
      updateGoal();
      reset();
    };
    proof.oninput = updateGoal;
    const examples = Array.from(document.querySelectorAll(".model pre code"), block => {
      const lines = block.textContent.split("\n");
      const rhs = name => lines.find(line => line.startsWith(name + " ") && line.includes(" = ")).split(" = ")[1];
      return {implementation:rhs(name), proof:rhs("correct")};
    });
    function load(example) {
      get("implementation").value = example.implementation;
      savedProof = example.savedProof ?? example.proof;
      proof.value = example.proof;
      updateGoal();
      reset();
    }
    get("example").onclick = () => load(examples[0]);
    get("broken").onclick = () => load(examples[1]);
    guide = ruleChallenge(kind, examples, load, () => ({
      implementation:get("implementation").value, proof:proof.value, savedProof
    }));
    readJob = () => ({op:"check", task, implementation:get("implementation").value.trim(),
      proof:get("proof").value.trim()});
  }
  get("example").onclick();

  const messages = {
    busy:"The checker is busy. Try again in a few seconds.",
    invalid:"Check the fields. Use the example as a guide to allowed expressions and values.",
    open:"Proof unfinished. Replace the placeholder with a proof and check again.",
    rejected:"AnTT rejected this rule or proof. A failed proof alone doesn’t show the rule is wrong. Compare your work with the reference under Inspect the mathematics.",
    expired:"The session ended. Run a fresh check to download this example.",
    missing:"This check has expired. Run it again before downloading.",
    rate_limited:"Too many requests. Wait a minute and try again.",
    timeout:"The time limit expired. No verdict was recorded.",
    failed:"Live checking is unavailable. You can still use the recorded example above."
  };
  function fail(code) {
    if (code === "expired") token = null;
    throw new Error(Object.hasOwn(messages, code) ? code : "failed");
  }
  async function post(route, body, signal) {
    const headers = {"Content-Type":"application/json"};
    if (route !== "session") headers.Authorization = "Bearer " + token;
    if (route === "check") headers.Accept = "application/x-ndjson";
    const response = await fetch("/api/" + route, {
      method:"POST", body:JSON.stringify(body), headers, signal,
      credentials:"omit", redirect:"error", mode:"same-origin", cache:"no-store"
    });
    if (response.status === 429) fail("rate_limited");
    if (!response.ok) fail((await response.json()).status);
    return response;
  }

  async function result(response) {
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "", final, beats = 0;
    while (true) {
      const {value, done} = await reader.read();
      if (done) break;
      const lines = (buffer + value).split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        if (final) fail("failed");
        const row = JSON.parse(line);
        if (row.status === "submitted") status("Submitted. Waiting for AnTT…");
        else if (row.status === "pending") status("Still waiting for AnTT · " + (++beats * 2) + " s");
        else final = row;
      }
    }
    if (buffer || !final) fail("failed");
    if (final.status === "rejected" && guide) return final;
    if (final.status !== "verified") fail(final.status);
    if (!final.id || !Number.isInteger(final.checked) || final.checked <= 0) fail("failed");
    return final;
  }

  function render(row) {
    if (row.status === "rejected") {
      status(guide.rejected(row) || messages.rejected, "error");
      return;
    }
    const line = text => {
      const p = document.createElement("p");
      p.textContent = text;
      trace.append(p);
    };
    if (kind === "retry") row.rows.forEach(([a,b,outcome], i) =>
      line((i+1) + ". " + data.outcomes[outcome] + " · Ines " + money(a) + " · Tomas " + money(b)));
    if (kind === "factory") {
      const s = row.state;
      line("Credit " + money(s.credit) + " · Returned " + money(s.returned) + " · Sales " + money(s.earned));
      line("Stock left · Water " + s.stocks[0] + " · Tea " + s.stocks[1]);
    }
    verifiedId = row.id;
    const complete = guide?.verified() ? "Challenge complete. " : "";
    status(complete + "Verified by AnTT · " + row.checked + " declarations · " + (row.elapsed_ms/1000).toFixed(1) + " s", "verified");
  }

  async function run(download) {
    if (controller || (download && !verifiedId)) return;
    if (!download) reset();
    controller = new AbortController();
    const signal = controller.signal;
    const timer = setTimeout(() => controller.abort("timeout"), 40000);
    const focus = download ? get("download") : get("verify");
    get("inputs").disabled = get("verify").disabled = get("download").disabled = true;
    get("abort").hidden = false;
    get("abort").focus({preventScroll:true});
    status(download ? "Rechecking before download…" : "Contacting the checker…");
    try {
      if (!token) {
        const session = await (await post("session", {}, signal)).json();
        if (!session.token) fail("failed");
        token = session.token;
      }
      if (download) {
        const response = await post("export", {id:verifiedId}, signal);
        if (response.headers.get("Content-Type") !== "application/zip") fail("failed");
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await response.blob());
        link.download = "fable-" + kind + ".zip";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 30000);
        status("Rechecked. Your ZIP includes the model and instructions.", "verified");
      } else {
        render(await result(await post("check", readJob(), signal)));
      }
    } catch (err) {
      const code = signal.aborted ? signal.reason : err.message;
      if (code === "expired" || code === "missing" || !download) reset();
      if (code === "open" && get("proof")?.value.trim() === "?goal") {
        status("Proof unfinished. To put the proof back, select “Restore proof” and then “Check with AnTT”.", "open");
      } else {
        status(code === "cancel" ? "Stopped." : Object.hasOwn(messages, code) ? messages[code] : messages.failed, "error");
      }
    } finally {
      clearTimeout(timer);
      controller = null;
      get("inputs").disabled = get("verify").disabled = get("download").disabled = false;
      get("download").hidden = !verifiedId;
      if (document.activeElement === get("abort")) (focus.hidden ? get("verify") : focus).focus({preventScroll:true});
      get("abort").hidden = true;
    }
  }

  form.onsubmit = event => { event.preventDefault(); run(false); };
  get("abort").onclick = () => controller?.abort("cancel");
  get("download").onclick = () => run(true);
  panel.hidden = false;
})();
