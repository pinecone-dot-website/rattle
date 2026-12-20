"use strict";

const get = id => document.getElementById(id);
const lab = get("lab");
const data = JSON.parse(lab.dataset.recording);
const money = cents => "$" + (cents / 100).toFixed(2);
const show = (id, value) => { get(id).textContent = value; };

function explain(text, fault = false) {
  show("note", text);
  lab.classList.toggle("fault", fault);
}

function bank(id, row, decision) {
  const [ines, tomas] = row;
  const find = selector => get(id).querySelector(selector);
  find(".ines").textContent = money(ines);
  find(".tomas").textContent = money(tomas);
  find(".subtotal b").textContent = money(ines + tomas);
  find(".outcome").textContent = decision;
  find(".bar div").style.width = 100 * ines / (ines + tomas) + "%";
}

// Each click selects a recorded prefix. Reset never contacts a service.
function replay(render) {
  let step = 0;
  const selector = get("scenario");
  function update() {
    const key = selector.value;
    const next = render(key, data.cases[key], step);
    const total = (data.cases[key].requests || data.cases[key]).length;
    show("progress", "Step " + step + " of " + total);
    show("next", next || "Start over");
    get("previous").disabled = step === 0;
    get("next").onclick = () => {
      step = step === total ? 0 : step + 1;
      update();
    };
  }
  selector.onchange = () => { step = 0; update(); };
  get("previous").onclick = () => { step--; update(); };
  update();
  lab.hidden = false;
}
