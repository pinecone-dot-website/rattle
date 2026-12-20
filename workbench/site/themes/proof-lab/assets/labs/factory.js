const instructions = {
  short: "Water costs 75¢. Pay a quarter and let the machine hold partial payments.",
  refund: "Same price, different rule. Return partial payments immediately.",
  change: "Pay a dollar for 75¢ water. Where does the extra quarter go?",
  jam: "The dispenser jams. Can the machine keep any of the money?",
  cancel: "Put in two coins, then change your mind.",
  empty: "Only one tea remains. Try to buy two, one after the other."
};
const labels = {
  "coin 0": "Insert 25¢", "coin 1": "Insert $1.00", "buy 0": "Buy water",
  "buy 1": "Buy tea", "jam 0": "Jam dispenser", cancel: "Cancel purchase"
};

replay((key, steps, step) => {
  const state = steps[step - 1] || data.initial;
  const before = steps[step - 2] || data.initial;
  const next = steps[step];
  const returned = state.returned - before.returned;
  show("prompt", instructions[key]);
  for (const field of ["inserted", "credit", "returned", "earned"]) show(field, money(state[field]));
  for (const [i, name] of ["water", "tea"].entries()) {
    const stock = state.stocks[i];
    get(name).replaceChildren(...Array.from({length: stock}, () => document.createElement("i")));
    show(name + "-count", stock ? stock + " left" : "Sold out");
  }
  let note = "The machine starts with no credit. Each step replays one recorded action.";
  if (state.sold > before.sold) {
    note = (state.event === "buy 1" ? "Tea" : "Water") + " dispensed. " +
      (returned ? money(returned) + " returned in change." : "Exact payment. No change due.");
  } else if (returned) {
    const reason = {refund: "Underpaid", empty: "Sold out", cancel: "Cancelled", jam: "Dispenser jammed"};
    note = reason[key] + ". All " + money(returned) + " returned. Stock is unchanged.";
  } else if (state.event === "buy 0") {
    note = "Underpaid. Your quarter stays in credit. Choose the refund scenario to compare a different verified rule.";
  } else if (step) {
    note = money(state.credit) + " available. " + (key === "empty" && !state.stocks[1] ? "Tea is sold out." : "No item dispensed yet.");
  }
  explain(note);
  return next && labels[next.event];
}, {
  short: underpayment("short"),
  refund: underpayment("refund")
});

function underpayment(key) {
  const choices = ["Keep the credit", "Return the coin"];
  return {
    prompt: "You press Buy water with only 25¢. What will the machine do?",
    choices,
    answer: choices[data.cases[key].at(-1).returned ? 1 : 0]
  };
}
