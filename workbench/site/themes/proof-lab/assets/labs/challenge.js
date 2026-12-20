// Only associate a recording with its own rule. Keep word boundaries intact.
function ruleChallenge(kind, examples, load, draft) {
  const ledger = kind === "ledger";
  const rule = get("implementation");
  const evidence = get("counterexample");
  const hint = get("hint");
  const advance = get("advance");
  const normal = text => text.trim().replace(/ +/g, " ");
  const faulty = () => normal(rule.value) === normal(examples[1].implementation);
  let step = 0, saved;
  const [ines, tomas] = data.opening || [];
  const amount = ledger ? data.minimum + data.comparison.length - 1 : null;
  const recorded = ledger
    ? {inputs:[tomas, ines, amount], actual:data.comparison.at(-1), expected:data.checked.at(-1)}
    : {inputs:[data.capacity, 3], actual:data.comparison[3], expected:data.checked[3]};
  const passing = ledger
    ? "Tomas sends all " + money(tomas) + " to Ines. The transfer goes through and their total stays at " + money(ines + tomas) + "."
    : "An empty lot with " + data.capacity + " spaces has " + data.checked[0] + " free spaces.";
  const test = ledger ? "Try sending " + money(amount) : "Park 3 cars";

  function parkingCase({inputs:[capacity, used], actual, expected}) {
    const spaces = n => n + (n === 1 ? " free space" : " free spaces");
    show("case-input", capacity + (capacity === 1 ? " space" : " spaces") +
      " · " + used + (used === 1 ? " car parked" : " cars parked"));
    show("actual", spaces(actual));
    show("expected", spaces(expected));
    const reason = used > capacity
      ? "The lot is over capacity, so no spaces are free."
      : "Free and occupied spaces must add up to capacity.";
    show("promise", reason + " Here " + actual + " + " + used + " = " + (actual + used) +
      " instead of " + Math.max(capacity, used) + ".");
    show("case-advice", "Subtract the occupied spaces from the capacity. Subtraction stops at zero when the lot is full or over capacity.");
  }

  function transferCase({inputs:[sender, receiver, cents], actual, expected}) {
    const outcome = ([a, b, approved]) => (approved ? "Approved" : "Declined") +
      " · " + money(a + b) + " total\nTomas " + money(a) + " · Ines " + money(b);
    show("case-input", "Tomas has " + money(sender) + " and Ines has " + money(receiver) +
      ". Tomas tries to send her " + money(cents) + ".");
    show("actual", outcome(actual));
    show("expected", outcome(expected));
    const delta = actual[0] + actual[1] - sender - receiver;
    const reason = expected[2]
      ? "Tomas can cover the payment. The bank must approve it and move exactly " + money(cents) + "."
      : "Tomas is short by " + money(cents - sender) + ". The bank must decline and leave both balances unchanged.";
    show("promise", reason + (delta ? " This rule " + (delta > 0 ? "creates " : "loses ") + money(Math.abs(delta)) + "." : ""));
    show("case-advice", actual[2] !== expected[2]
      ? "Use (leb amount sender) as the test in cond. An exact balance is enough to pay."
      : expected[2] ? "Subtract amount from sender and add it to receiver in the approval branch."
                    : "Return (sender, receiver, false) when the sender cannot pay.");
  }

  function display(example, live) {
    if (live || !step) get("verdict").after(evidence);
    else get("case-slot").append(evidence);
    show("case-title", live ? "Counterexample · Your rule" :
      step ? "Recorded counterexample · Faulty rule from step 2" : "Recorded counterexample");
    if (ledger) transferCase(example);
    else parkingCase(example);
    get("case-hint").open = false;
    get("case-hint").hidden = !live && step !== 0;
    evidence.hidden = false;
  }

  function clear() {
    // The guide describes the original mistake even while the visitor types.
    // Outside it, only show evidence for the exact rule that was rejected.
    if (step !== 3) evidence.hidden = true;
    else if (evidence.hidden || evidence.parentElement !== get("case-slot")) display(recorded, false);
    if (step === 3) {
      if (hint.hidden) {
        show("stage", "3 of 3 · Repair the rule");
        show("instruction", "Edit the rule below, then select “Check with AnTT”. We’ll reuse the original proof.");
      }
      hint.hidden = false;
    }
  }

  function enter(next) {
    step = next;
    const preview = step === 1 || step === 2;
    rule.readOnly = preview;
    get("verify").hidden = get("verify").disabled = preview;
    get("examples").hidden = get("proof-field").hidden = step !== 0;
    advance.classList.toggle("primary", step !== 3);
    get("leave").hidden = step === 0;
    hint.hidden = true;
    hint.open = false;
    if (!step) {
      show("stage", ledger ? "Can you prevent an overdraft?" : "Can you fix the parking counter?");
      show("instruction", "Find a failing input and repair the rule in three steps.");
      show("advance", "Start challenge");
    } else if (preview) {
      show("stage", step === 1 ? "1 of 3 · Recorded example" : "2 of 3 · Same input, faulty rule");
      show("instruction", step === 1 ? passing : "This still works. " + passing + " Try a harder case.");
      show("advance", step === 1 ? (ledger ? "Remove the funds check" : "Switch to addition") : test);
    } else {
      show("advance", "Start over");
    }
    if (!step) load(saved);
    else load(examples[step === 1 ? 0 : 1]);
    if (step === 3) get("guide").focus();
    else advance.focus();
  }

  advance.onclick = () => {
    if (!step) saved = draft();
    enter(step === 3 ? 1 : step + 1);
  };
  get("leave").onclick = () => enter(0);
  get("edit-rule").onclick = () => rule.focus();

  return {
    clear,
    rejected(row) {
      if (row.counterexample) {
        display(row.counterexample, true);
        return "AnTT rejected the proof. Here’s one input where your rule breaks the contract.";
      }
      if (row.samples_passed) {
        return "AnTT rejected the proof. Your rule passed all " + row.samples_passed +
          " sample cases. More inputs are possible, so the rule is still unverified.";
      }
      if (faulty()) {
        display(recorded, false);
        return "AnTT rejected this rule or proof. The recorded counterexample shows where this rule fails.";
      }
    },
    verified() {
      if (step !== 3 || faulty()) return false;
      evidence.hidden = true;
      hint.hidden = true;
      show("stage", "Challenge complete");
      show("instruction", "AnTT checked your repair for every input covered by the contract.");
      return true;
    }
  };
}
