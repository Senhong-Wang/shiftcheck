"use strict";

const { shifts, baseline, seed } = runData;
const byId = id => document.getElementById(id);
const show = (id, value) => { byId(id).textContent = value; };
const sum = measure => shifts.reduce((total, row) => total + measure(row), 0);
const defects = sum(row => row.defects);
const maxDefects = Math.max(...shifts.map(row => row.defects));
const budget = byId("budget");
const rules = document.querySelectorAll('input[name="rule"]');
const params = new URLSearchParams(location.search);
const requested = params.get("slots");
const start = shifts.findIndex(row => String(row.shift) === params.get("shift"));
let selected = Math.max(start, 0);
let rule = params.get("rule") === "raw" ? "raw" : "adjusted";
budget.value = /^\d+$/.test(requested) && Number(requested) <= Number(budget.max)
  ? requested : baseline;
for (const input of rules) input.checked = input.value === rule;

show("length", shifts.length);
show("defects", defects);
show("parts", sum(row => row.parts).toLocaleString("en-US"));
show("seed", "Simulation seed " + seed);
const capacityMisses = (row, k) => Math.max(0, row.defects - k);
const inspections = k => sum(row => Math.min(row.parts, k));
const misses = (key, k) => sum(row => row[key][k]);
const quantity = (n, word) => n + " " + word + (n === 1 ? "" : "s");

function remember() {
  // Opening the files directly also works, without relying on a web server.
  if (!/^https?:$/.test(location.protocol)) return;
  const url = new URL(location.href);
  url.searchParams.set("slots", budget.value);
  url.searchParams.set("rule", rule);
  url.searchParams.set("shift", shifts[selected].shift);
  history.replaceState(null, "", url);
}

// Keep the radio inputs in place so the arrow keys move between adjacent shifts.
byId("columns").style.setProperty("--rows", maxDefects);
for (let n = 0; n <= maxDefects; n += 3) {
  const line = document.createElement("span");
  line.style.bottom = (n / maxDefects * 100) + "%";
  line.textContent = n;
  byId("grid").append(line);
}
const columns = shifts.map((row, i) => {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "shift";
  input.checked = i === selected;
  input.addEventListener("change", () => selectShift(i));
  const stack = document.createElement("span");
  stack.className = "stack";
  for (let j = 0; j < row.defects; j++) stack.append(document.createElement("i"));
  const number = document.createElement("span");
  number.className = "number";
  number.textContent = row.shift;
  label.append(input, stack, number);
  byId("columns").append(label);
  return { input, blocks: [...stack.children] };
});

function describe(row, k) {
  const lost = row[rule][k];
  return `${row.defects - lost} found · ${lost} missed · ${capacityMisses(row, k)} unavoidable`;
}

function readout(k) {
  show("selected", "Shift " + shifts[selected].shift);
  show("details", describe(shifts[selected], k));
  byId("prev").disabled = selected === 0;
  byId("next").disabled = selected === shifts.length - 1;
}

function selectShift(index) {
  selected = index;
  columns[index].input.checked = true;
  readout(Number(budget.value));
  remember();
}

function plot(k) {
  for (const [i, row] of shifts.entries()) {
    const { input, blocks } = columns[i];
    input.setAttribute("aria-label", `Shift ${row.shift}, ${describe(row, k)}`);
    const found = row.defects - row[rule][k];
    blocks.forEach((block, j) => { block.className = j < found ? "hit" : "miss"; });
  }
  readout(k);
}

function comparison(k) {
  const preview = k === baseline;
  const target = preview ? 12 : k;
  const cost = inspections(target) - inspections(baseline);
  const gain = misses(rule, baseline) - misses(rule, target);
  const checks = Math.abs(cost) + (cost > 0 ? " more checks" : " fewer checks");
  const result = gain === 0 ? "the same number of defects"
    : Math.abs(gain) + (gain > 0 ? " more" : " fewer") + (Math.abs(gain) === 1 ? " defect" : " defects");
  show("change", preview
    ? `Moving to 12 takes ${checks} and finds ${result}.`
    : `Compared with ${baseline} per shift, you run ${checks} and find ${result}.`);
  show("action", preview ? "Try 12 per shift" : "Back to " + baseline + " per shift");
}

function bar(id, count, active = false) {
  const label = byId(id + "-count");
  label.textContent = id === "random" ? count.toFixed(1) : count;
  label.parentElement.classList.toggle("active", active);
  label.parentElement.querySelector("i").style.width = (100 * count / defects) + "%";
}

function explain(k, checks, floor, lost) {
  const random = sum(row => row.defects * (row.parts - Math.min(k, row.parts)) / row.parts);
  bar("random", random);
  bar("adjusted", misses("adjusted", k), rule === "adjusted");
  bar("raw", misses("raw", k), rule === "raw");
  bar("perfect", floor);
  const pooled = Math.max(0, defects - checks);
  const difference = floor - pooled;
  const gap = lost - floor;
  show("question", floor === 0 ? "Could every defect be found?" : `Why at least ${floor} ${floor === 1 ? "miss" : "misses"}?`);
  let reason;
  if (k === 0) {
    reason = "Without inspections, every defect goes undetected. Increase the limit to compare the two rules.";
  } else if (floor === 0) {
    reason = "Every shift has enough slots to cover all its defects. A perfect ranking would catch every one.";
  } else if (difference > 0) {
    reason = `With perfect ranking and a shared pool of ${checks} checks, ${pooled} would be missed. Slots expire each shift, so busy shifts lose the chance to catch ${difference} more.`;
  } else {
    reason = `Every shift has at least as many defects as slots. Even with perfect ranking, ${checks} checks can catch only ${checks} of ${defects} defects.`;
  }
  show("explanation", reason);
  show("gap", gap ? `The selected rule misses ${quantity(gap, "defect")} beyond this limit. Scratches leave no force signal, so better ranking alone may not close the gap.`
    : "The selected rule reaches the best possible result at this limit.");
}

function render() {
  const k = Number(budget.value);
  const lost = misses(rule, k);
  const floor = sum(row => capacityMisses(row, k));
  const checks = inspections(k);
  show("slots", k);
  byId("minus").disabled = k === 0;
  byId("plus").disabled = k === Number(budget.max);
  budget.style.setProperty("--progress", (100 * k / Number(budget.max)) + "%");
  show("rule-note", rule === "adjusted"
    ? "Subtract each press’s historical mean, then check the largest differences first."
    : "Check the highest force readings first, regardless of which press made the part.");
  show("checks", checks);
  show("found", defects - lost);
  show("missed", lost);
  show("minimum", floor);
  comparison(k);
  plot(k);
  explain(k, checks, floor, lost);
}

function setBudget(value) {
  budget.value = value;
  render();
  remember();
}

budget.addEventListener("input", render);
budget.addEventListener("change", remember);
byId("minus").onclick = () => setBudget(Number(budget.value) - 1);
byId("plus").onclick = () => setBudget(Number(budget.value) + 1);
byId("compare").onclick = () => setBudget(Number(budget.value) === baseline ? 12 : baseline);
byId("prev").onclick = () => selectShift(selected - 1);
byId("next").onclick = () => selectShift(selected + 1);
for (const input of rules) {
  input.addEventListener("change", () => {
    rule = input.value;
    render();
    remember();
  });
}
render();
