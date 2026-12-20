const amount = get("amount");
const presets = lab.querySelectorAll("[data-cents]");
amount.min = data.minimum;
amount.max = data.minimum + data.checked.length - 1;
amount.value = amount.max;

function transfer() {
  const cents = Number(amount.value);
  const index = cents - data.minimum;
  const [tomas, ines, approved] = data.checked[index];
  const [otherTomas, otherInes] = data.comparison[index];
  show("value", money(cents));
  amount.setAttribute("aria-valuetext", money(cents));
  for (const button of presets) {
    button.setAttribute("aria-pressed", button.dataset.cents === amount.value);
  }
  bank("reference", [ines, tomas], approved ? "Approved" : "Declined");
  bank("control", [otherInes, otherTomas], "Approved");
  const extra = otherTomas + otherInes - ines - tomas;
  if (extra) {
    explain("The faulty bank created " + money(extra) + ". It credited Ines the full amount while Tomas’s balance stopped at zero.", true);
  } else if (tomas === 0) {
    explain("An exact match. Both banks approve, leaving Tomas with zero. Now try one cent more.");
  } else {
    explain("Both programs work for this amount. A successful example alone cannot prove the rule.");
  }
}
amount.oninput = transfer;
for (const button of presets) {
  button.onclick = () => { amount.value = button.dataset.cents; transfer(); };
}
transfer();
lab.hidden = false;
