const form = document.getElementById("setup");
const $ = (id) => document.getElementById(id);
let watching = false;
let lastAlarm = -1;
let phoneTimer = null;

function ticks(box, name, keys, chosen, label) {
  box.replaceChildren(...keys.map((key) => {
    const row = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = name;
    input.value = key;
    input.checked = chosen.includes(key);
    row.append(input, label(key));
    return row;
  }));
}

function capital(text) {
  return text[0].toUpperCase() + text.slice(1);
}

function showMode() {
  const mode = MODES[form.mode.value];
  const gym = form.mode.value === "gym";
  const pose = gym || form.mode.value === "body";
  $("hint").textContent = mode.hint;
  $("exercise-box").hidden = !gym;
  $("objects-box").hidden = !mode.objects.length;
  $("model-row").hidden = pose;
  ticks($("objects"), "objects", mode.objects, mode.default_objects, capital);
  ticks($("checks"), "checks", mode.checks, mode.default_checks, (key) => CHECKS[key]);
  showExtras();
}

function showExtras() {
  const ticked = [...form.querySelectorAll("[name=checks]:checked")].map((i) => i.value);
  $("line-row").hidden = !ticked.includes("line");
  $("limit-row").hidden = !ticked.includes("limit");
  $("zone-note").hidden = !ticked.includes("zone");
}

function showExercise() {
  $("exercise-view").textContent = form.exercise.selectedOptions[0].dataset.view.toLowerCase();
}

function showSource() {
  for (const part of form.querySelectorAll("[data-source]")) {
    part.hidden = part.dataset.source !== form.source.value;
  }
  clearInterval(phoneTimer);
  if (form.source.value === "phone") showPhone();
}

async function showPhone() {
  try {
    const answer = await fetch("/phone", { method: "POST" });
    const body = await answer.json();
    if (!answer.ok) throw new Error(body.error);
    $("qr").innerHTML = body.qr; // made by our own server
    $("phone-url").textContent = $("phone-url").href = body.url;
    $("phone-url").hidden = false;
  } catch (error) {
    $("phone-state").textContent = error.message;
    return;
  }
  const check = async () => {
    try {
      const { connected } = await (await fetch("/phone")).json();
      $("phone-state").textContent = connected ? "Phone connected. Press Start." : "Scan this with your phone camera.";
      $("phone-state").classList.toggle("ok", connected);
      $("qr").hidden = connected;
    } catch { /* the main status line already reports a lost app */ }
  };
  clearInterval(phoneTimer);
  phoneTimer = setInterval(check, 1500);
  check();
}

function showError(text) {
  $("error").textContent = text;
  $("error").hidden = !text;
}

function setRunning(on) {
  $("go").hidden = on;
  $("stop").hidden = !on;
}

function drawStones(numbers) {
  $("stones").replaceChildren(...numbers.map((n) => {
    const stone = document.createElement("div");
    stone.className = "stone";
    const title = document.createElement("h2");
    title.textContent = n.label;
    const big = document.createElement("strong");
    big.textContent = n.total ?? n.now;
    stone.append(title, big);
    const lines = [...n.lines];
    if (!lines.length || n.label === "person") lines.unshift(n.total === null ? "in view" : `total, ${n.now} in view`);
    if (n.up !== null) lines.push(`${n.up} up, ${n.down} down`);
    for (const text of lines) {
      const small = document.createElement("small");
      small.textContent = text;
      stone.append(small);
    }
    return stone;
  }));
}

function drawAlerts(alerts, session) {
  $("live").hidden = !alerts.length;
  const box = $("live-alerts");
  if (box.dataset.first === String(alerts[0]?.id)) return;
  box.dataset.first = String(alerts[0]?.id);
  box.replaceChildren(...alerts.map((a) => {
    const link = document.createElement("a");
    link.href = `/alerts?session=${session}`;
    const img = document.createElement("img");
    img.src = `/evidence/${a.photo}`;
    img.alt = "";
    const text = document.createElement("span");
    text.textContent = `${a.name} at ${Math.floor(a.second / 60)}:${String(Math.floor(a.second % 60)).padStart(2, "0")}`;
    link.append(img, text);
    return link;
  }));
}

function showAlarm(events) {
  if (!events.length) return;
  Alarm.playNewest(events);
  const newest = events[events.length - 1];
  $("alarm").textContent = newest.detail && newest.detail !== newest.name ? `${newest.name}: ${newest.detail}` : newest.name;
  $("alarm").hidden = false;
  clearTimeout(showAlarm.timer);
  showAlarm.timer = setTimeout(() => { $("alarm").hidden = true; }, 4000);
}

function openFeed() {
  $("feed").src = `/feed?t=${Date.now()}`;
  $("frame").hidden = false;
  $("empty").hidden = true;
}

async function follow() {
  if (watching) return;
  watching = true;
  let failures = 0;
  while (true) {
    let s;
    try {
      s = await (await fetch(`/status?after=${lastAlarm}`)).json();
      failures = 0;
    } catch {
      if (++failures > 5) {
        $("message").textContent = "Lost contact with the app. Is it still running?";
        break;
      }
      await new Promise((done) => setTimeout(done, 1000));
      continue;
    }
    $("message").textContent = s.message || "Ready";
    $("speed").textContent = s.speed ? `${s.speed} frames checked per second` : "";
    $("progress").hidden = s.progress === null;
    $("progress").value = s.progress ?? 0;
    lastAlarm = s.last;
    showAlarm(s.alarms);
    $("frame").classList.toggle("markable", s.running && s.zone);
    if (!s.running) $("clear-zone").hidden = true;
    drawStones(s.numbers);
    drawAlerts(s.alerts, s.session);
    setRunning(s.running);
    if (s.has_picture && $("frame").hidden) openFeed();
    if (!s.running) break;
    await new Promise((done) => setTimeout(done, 600));
  }
  watching = false;
}

form.addEventListener("change", (event) => {
  if (event.target.name === "mode") showMode();
  if (event.target.name === "checks") showExtras();
  if (event.target.name === "source") showSource();
  if (event.target.name === "exercise") showExercise();
});
form.line_at.addEventListener("input", () => {
  form.line_at.nextElementSibling.textContent = `${form.line_at.value}%`;
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("");
  Alarm.wake();
  $("go").disabled = true;
  $("message").textContent = "Sending";
  try {
    const answer = await fetch("/start", { method: "POST", body: new FormData(form) });
    const body = await answer.json();
    if (!answer.ok) throw new Error(body.error);
    $("frame").hidden = true;
    $("empty").hidden = true;
    follow();
  } catch (error) {
    showError(error.message);
    $("message").textContent = "Ready";
  } finally {
    $("go").disabled = false;
  }
});
$("stop").addEventListener("click", () => {
  $("message").textContent = "Stopping";
  fetch("/stop", { method: "POST" });
});

$("mute").addEventListener("click", () => {
  Alarm.muted = !Alarm.muted;
  if (Alarm.muted) speechSynthesis?.cancel();
  $("mute").setAttribute("aria-pressed", String(Alarm.muted));
  $("mute").textContent = Alarm.muted ? "Alarms muted" : "Mute alarms";
});

// Marked area: drag a box on the picture
function sendZone(zone) {
  const body = new FormData();
  for (const [key, value] of Object.entries(zone)) body.set(key, value);
  $("clear-zone").hidden = !("x1" in zone);
  return fetch("/zone", { method: "POST", body });
}

$("frame").addEventListener("pointerdown", (event) => {
  if (!$("frame").classList.contains("markable")) return;
  event.preventDefault();
  const edge = $("frame").getBoundingClientRect();
  const at = (e) => [(e.clientX - edge.left) / edge.width, (e.clientY - edge.top) / edge.height].map((v) => Math.min(1, Math.max(0, v)));
  const [x1, y1] = at(event);
  const box = $("drag");
  const move = (e) => {
    const [x, y] = at(e);
    box.hidden = false;
    box.style.left = `${100 * Math.min(x, x1)}%`;
    box.style.top = `${100 * Math.min(y, y1)}%`;
    box.style.width = `${100 * Math.abs(x - x1)}%`;
    box.style.height = `${100 * Math.abs(y - y1)}%`;
  };
  const end = (e) => {
    $("frame").removeEventListener("pointermove", move);
    box.hidden = true;
    const [x2, y2] = at(e);
    if (e.type === "pointerup" && Math.abs(x2 - x1) > 0.03 && Math.abs(y2 - y1) > 0.03) sendZone({ x1, y1, x2, y2 });
  };
  $("frame").setPointerCapture(event.pointerId);
  $("frame").addEventListener("pointermove", move);
  $("frame").addEventListener("pointerup", end, { once: true });
  $("frame").addEventListener("pointercancel", end, { once: true });
});
$("clear-zone").addEventListener("click", () => sendZone({}));

showMode();
showExercise();
showSource();
follow();
