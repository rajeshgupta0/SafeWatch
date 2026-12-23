function read(box) {
  const rule = {};
  for (const field of box.querySelectorAll("[name]")) {
    rule[field.name] = field.type === "checkbox" ? field.checked : field.value;
  }
  return rule;
}

const boxes = [...document.querySelectorAll(".rule")];
const saved = document.getElementById("saved");

for (const box of boxes) {
  box.querySelector("button").addEventListener("click", () => {
    Alarm.wake();
    const rule = read(box);
    Alarm.play({ ...rule, volume: Number(rule.volume), say: rule.say.replace("{detail}", "Go lower") });
  });
  box.addEventListener("input", () => { saved.textContent = "Not saved yet."; });
}

document.getElementById("save").addEventListener("click", async () => {
  const rules = Object.fromEntries(boxes.map((box) => [box.dataset.kind, read(box)]));
  try {
    const answer = await fetch("/alarms", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(rules),
    });
    if (!answer.ok) throw new Error();
    saved.textContent = "Saved. A running session uses the new settings at once.";
  } catch {
    saved.textContent = "Not saved. Is the app still running?";
  }
});
