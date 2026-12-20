const stories = {
  duplicate: [
    "Ines sends Tomas $25.25. Her phone loses the confirmation.",
    "Both banks moved $25.25. Retry the same payment with ID 1. Should the money move again?",
    "Both totals still match. The faulty bank charged Ines twice, leaving her $25.25 short. The verified bank returned its first answer."
  ],
  fresh: [
    "Ines wants to make two separate payments of $25.25 each.",
    "The first payment succeeded. Send the same amount with a new ID.",
    "Both banks charged twice, correctly. A fresh ID signals a new payment, even when the amount is identical."
  ],
  late: [
    "Tomas has $30.00. He tries to pay Ines $50.00.",
    "Both banks declined. Ines now sends Tomas $25.25 in a separate payment.",
    "Tomas can now afford $50.00. What happens if his phone retries the original request?",
    "The faulty bank forgot the decline and moved $50.00. The verified bank still has the original receipt and leaves the balances alone."
  ],
  conflict: [
    "Send $25.25 from Ines to Tomas, then reuse the payment ID for a different amount.",
    "Change the amount by one cent but keep ID 1. Should the bank report success?",
    "Only the verified bank flagged the conflict. The faulty bank reused an approval for the wrong amount. Neither moved money a second time."
  ]
};

const balances = ["duplicate", "fresh"].map(key => money(data.cases[key].checked.at(-1)[0]));

replay((key, history, step) => {
  const next = history.requests[step];
  const request = history.requests[step - 1];
  const duplicate = step > 1 && request.id === 1;
  const diverged = !next && key !== "fresh";
  show("prompt", request
    ? "ID " + request.id + " · " + (request.side ? "Tomas → Ines" : "Ines → Tomas") + " · " + money(request.cents)
    : "Opening balances · No payments yet");
  for (const [id, rows] of [["reference", history.checked], ["control", history.comparison]]) {
    const row = rows[step - 1];
    let decision = row ? data.outcomes[row[2]] : "Ready";
    if (duplicate && key !== "conflict") {
      if (id === "reference") decision += " · Original receipt";
      else decision += key === "late" ? " · Charged on retry" : " · Charged again";
    }
    bank(id, row || data.opening, decision);
  }
  explain(stories[key][step], diverged);
  if (!next) return;
  const verb = step && next.id === 1 && key !== "conflict" ? "Retry " : "Send ";
  return verb + money(next.cents) + " · ID " + next.id;
}, {
  duplicate: {
    prompt: "After the retry, how much will Ines have at the verified bank?",
    choices: balances,
    answer: balances[0]
  },
  fresh: {
    prompt: "With a new payment ID, how much will Ines have at the verified bank?",
    choices: balances,
    answer: balances[1]
  }
});
