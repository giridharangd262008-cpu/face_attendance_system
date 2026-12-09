const video = document.getElementById("video");
const canvas = document.getElementById("canvas");
const frame = document.getElementById("frame");
const statusEl = document.getElementById("status");
const scanBtn = document.getElementById("scanBtn");

let resetTimer = null;

function setState(frameState, message, statusClass) {
  frame.classList.remove("armed", "busy", "success", "error");
  frame.classList.add(frameState);
  statusEl.textContent = message;
  statusEl.className = "status-line " + statusClass;
}

async function init() {
  try {
    await WebcamCapture.start(video);
    setState("armed", "Ready \u2014 tap Scan", "neutral");
    scanBtn.disabled = false;
  } catch (err) {
    setState("error", WebcamCapture.describeError(err), "err");
  }
}

async function doScan() {
  clearTimeout(resetTimer);
  scanBtn.disabled = true;
  setState("busy", "Scanning\u2026", "neutral");

  const dataUrl = WebcamCapture.captureDataUrl(video, canvas);

  try {
    const resp = await fetch("/api/checkin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image: dataUrl }),
    });
    const data = await resp.json();
    setState(data.success ? "success" : "error", data.message || "Could not verify that face.", data.success ? "ok" : "err");
  } catch (err) {
    setState("error", "Network error \u2014 is the server running?", "err");
  }

  resetTimer = setTimeout(() => {
    setState("armed", "Ready \u2014 tap Scan", "neutral");
    scanBtn.disabled = false;
  }, 2600);
}

scanBtn.addEventListener("click", doScan);
window.addEventListener("beforeunload", () => WebcamCapture.stop());

init();
