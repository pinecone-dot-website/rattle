const amount = get("amount");
const presets = lab.querySelectorAll("[data-cents]");
const modes = lab.querySelectorAll("[data-mode]");
const limit = 2 ** data.width;
let mode = "wrapping";
amount.min = data.minimum;
amount.max = data.minimum + data.checked.length - 1;
amount.value = 36;

// Draw the true sum with one extra cell for the carry the card cannot store.
function register(total, dropped) {
  const cells = [];
  for (let bit = data.width; bit >= 0; bit--) {
    const cell = document.createElement("span");
    cell.textContent = Math.floor(total / 2 ** bit) % 2;
    cell.className = (bit === data.width ? "carry" : "") + (cell.textContent === "1" ? " on" : "")
      + (bit === data.width && dropped ? " dropped" : "");
    cells.push(cell);
  }
  get("bits").replaceChildren(...cells);
}

function deposit() {
  const cents = Number(amount.value);
  const [balance, refund] = data[mode][cents - data.minimum];
  const total = data.opening + cents;
  const over = total >= limit;
  show("value", money(cents));
  amount.setAttribute("aria-valuetext", money(cents));
  for (const button of presets) button.setAttribute("aria-pressed", button.dataset.cents === amount.value);
  for (const button of modes) button.setAttribute("aria-pressed", button.dataset.mode === mode);
  register(total, over && mode === "wrapping");
  show("sum", over
    ? "The true sum, " + total.toLocaleString("en-US") + " cents, needs " + (data.width + 1) + " bits."
    : total.toLocaleString("en-US") + " cents fits in " + data.width + " bits.");
  show("balance", money(balance));
  show("refund", money(refund));
  const lost = total - balance - refund;
  if (lost && mode === "wrapping") {
    explain("Counterexample. The card dropped the 17th bit and " + money(lost) + " disappeared. Ines deposited money and ended up with less.", true);
  } else if (lost) {
    explain("Counterexample. The card stopped at its limit and " + money(lost) + " disappeared without a refund.", true);
  } else if (refund) {
    explain("Declined. The card keeps " + money(balance) + " and hands back " + money(refund) + ". Every cent is accounted for.");
  } else if (mode !== "checked") {
    explain("This deposit fits, so every rule agrees. A passing example says nothing about one cent more.");
  } else {
    explain("The deposit fits and is accepted. AnTT checked this rule for every width, balance and deposit.");
  }
}
amount.oninput = deposit;
for (const button of presets) button.onclick = () => { amount.value = button.dataset.cents; deposit(); };
for (const button of modes) button.onclick = () => { mode = button.dataset.mode; deposit(); };
deposit();
lab.hidden = false;
