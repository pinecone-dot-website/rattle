const used = get("used");
const modes = lab.querySelectorAll("[data-mode]");
let mode = "comparison";
used.max = data.checked.length - 1;

function count() {
  const n = Number(used.value);
  const free = data.checked[n];
  const result = data[mode][n];
  const fixed = mode === "checked";
  show("value", n);
  const spaces = Array.from({length: data.capacity}, (_, i) => {
    const space = document.createElement("span");
    if (i < n) space.className = "occupied";
    return space;
  });
  get("spaces").replaceChildren(...spaces);
  show("lot", n > data.capacity ? (n - data.capacity) + " over capacity" : n + " of " + data.capacity + " occupied");
  show("formula", data.capacity + (fixed ? " − " : " + ") + n + " = " + result);
  show("free", free);
  for (const button of modes) button.setAttribute("aria-pressed", button.dataset.mode === mode);
  if (result !== free) {
    explain("Counterexample. The program reports " + result + " free spaces in a lot with only " + data.capacity + ". Try subtraction.", true);
  } else if (!fixed) {
    explain("Addition passes this one example. Try a nonempty lot to see why its proof failed.");
  } else {
    explain((n > data.capacity ? "Subtraction stops at zero. " : "The counts agree. ") +
      "AnTT checked the subtraction rule for every capacity and occupancy.");
  }
}
used.oninput = count;
for (const button of modes) button.onclick = () => { mode = button.dataset.mode; count(); };
count();
lab.hidden = false;
