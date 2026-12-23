const view = document.getElementById("view");
const state = document.getElementById("state");
const share = document.getElementById("share");
const flip = document.getElementById("flip");
const canvas = document.createElement("canvas");
let facing = "environment";
let sending = false;
let last = -1; // number of the newest alarm that was heard

async function openCamera() {
  view.srcObject?.getTracks().forEach((track) => track.stop());
  view.srcObject = await navigator.mediaDevices.getUserMedia({
    audio: false, video: { facingMode: facing, width: { ideal: 1280 }, height: { ideal: 720 } },
  });
  await view.play();
}

function picture() {
  const scale = Math.min(1, 960 / Math.max(view.videoWidth, view.videoHeight));
  canvas.width = Math.round(view.videoWidth * scale);
  canvas.height = Math.round(view.videoHeight * scale);
  canvas.getContext("2d").drawImage(view, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.75));
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

async function send() {
  let wanted = false;
  while (sending) {
    try {
      // while nothing is running on the laptop, only say hello and send no picture
      const body = wanted && view.videoWidth ? await picture() : null;
      const answer = await fetch(`${location.pathname}/frame?after=${last}`, { method: "POST", body });
      if (!answer.ok) throw new Error();
      const reply = await answer.json();
      wanted = reply.wanted;
      last = reply.last;
      Alarm.playNewest(reply.alarms);
      if (reply.alarms.length) {
        const newest = reply.alarms[reply.alarms.length - 1];
        state.textContent = newest.detail || newest.name;
        state.classList.add("hot");
        navigator.vibrate?.(300);
        setTimeout(() => state.classList.remove("hot"), 2500);
      } else if (!state.classList.contains("hot")) {
        state.textContent = wanted ? reply.message : "Connected. Press Start on the laptop.";
      }
      document.getElementById("count").textContent = wanted ? reply.numbers.map((n) => `${n.label} ${n.total ?? n.now}`).join(", ") : "";
      await pause(wanted ? 30 : 1000);
    } catch {
      state.textContent = "Lost the laptop. Check the Wi-Fi and that the app is running.";
      await pause(2000);
    }
  }
}

share.addEventListener("click", async () => {
  Alarm.wake();
  try {
    await openCamera();
  } catch (error) {
    state.textContent = error.name === "NotAllowedError"
      ? "Camera permission was refused. Allow it in the browser settings for this page."
      : "The camera could not be opened. Close other apps that use it.";
    return;
  }
  share.hidden = true;
  flip.hidden = false;
  navigator.wakeLock?.request("screen").catch(() => {}); // keep the screen on if allowed
  sending = true;
  send();
});

flip.addEventListener("click", () => {
  facing = facing === "environment" ? "user" : "environment";
  openCamera().catch(() => { state.textContent = "This phone has no other camera."; });
});
