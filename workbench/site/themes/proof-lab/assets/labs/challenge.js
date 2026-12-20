// Only associate a recording with its own rule. Keep word boundaries intact.
function ruleChallenge(kind, examples, load, draft) {
  const ledger = kind === "ledger";
  const rule = get("implementation");
  const evidence = get("counterexample");
  const hint = get("hint");
  const advance = get("advance");
  const normal = text => text.trim().replace(/\s*([(),+\-])\s*/g, "$1").replace(/ +/g, " ");
  const faulty = () => normal(rule.value) === normal(examples[1].implementation);
  let step = 0, saved;
  let passing, test;

  if (ledger) {
    const [ines, tomas] = data.opening;
    const amount = data.minimum + data.comparison.length - 1;
    const total = ([sender, receiver]) => sender + receiver;
    const actual = total(data.comparison.at(-1));
    const expected = total(data.checked.at(-1));
    passing = "Tomas sends all " + money(tomas) + " to Ines. The transfer goes through and their total stays at " + money(ines + tomas) + ".";
    test = "Try sending " + money(amount);
    show("case-input", "Tomas has " + money(tomas) + " and Ines has " + money(ines) + ". Tomas tries to send her " + money(amount) + ".");
    show("actual", "Approved · " + money(actual) + " total");
    show("expected", "Declined · " + money(expected) + " total");
    show("promise", "The total must stay the same. Tomas’s balance stops at zero but Ines gets the full amount, creating " + money(actual - expected) + ".");
  } else {
    const used = 3;
    const actual = data.comparison[used];
    passing = "An empty lot with " + data.capacity + " spaces has " + data.checked[0] + " free spaces.";
    test = "Park " + used + " cars";
    show("case-input", data.capacity + " spaces · " + used + " cars parked");
    show("actual", actual + " free spaces");
    show("expected", data.checked[used] + " free spaces");
    show("promise", "With room to spare, free and occupied spaces must add up to capacity. Here " + actual + " + " + used + " = " + (actual + used) + ", which exceeds " + data.capacity + ".");
  }

  function clear() {
    // The guide describes the original mistake even while the visitor types.
    // Outside it, only show evidence for the exact rule that was rejected.
    evidence.hidden = step !== 3;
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
    if (step) get("case-slot").append(evidence);
    else get("verdict").after(evidence);
    show("case-title", step ? "Recorded counterexample · Faulty rule from step 2" : "Recorded counterexample");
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

  return {
    clear,
    rejected() {
      if (!faulty()) return false;
      evidence.hidden = false;
      return true;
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
