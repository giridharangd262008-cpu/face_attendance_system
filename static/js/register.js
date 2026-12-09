const video = document.getElementById("video");
const canvas = document.getElementById("canvas");
const frame = document.getElementById("frame");
const statusEl = document.getElementById("status");
const captureBtn = document.getElementById("captureBtn");
const registerBtn = document.getElementById("registerBtn");
const nameInput = document.getElementById("nameInput");
const idInput = document.getElementById("idInput");

let capturedDataUrl = null;

function setStatus(message, cls) {
  statusEl.textContent = message;
  statusEl.className = "status-line " + cls;
}

function setFrameState(state) {
  frame.classList.remove("armed", "busy", "success", "error");
  frame.classList.add(state);
}

function updateRegisterEnabled() {
  registerBtn.disabled = !(capturedDataUrl && nameInput.value.trim());
}

async function init() {
  try {
    await WebcamCapture.start(video);
    setStatus("Ready \u2014 tap Capture Photo", "neutral");
    captureBtn.disabled = false;
  } catch (err) {
    setStatus(WebcamCapture.describeError(err), "err");
    setFrameState("error");
  }
}

function toggleCapture() {
  if (capturedDataUrl) {
    capturedDataUrl = null;
    canvas.style.display = "none";
    video.style.display = "block";
    captureBtn.textContent = "Capture Photo";
    setStatus("Ready \u2014 tap Capture Photo", "neutral");
    setFrameState("armed");
  } else {
    capturedDataUrl = WebcamCapture.captureDataUrl(video, canvas);
    video.style.display = "none";
    canvas.style.display = "block";
    captureBtn.textContent = "Retake";
    setStatus("Photo captured", "ok");
    setFrameState("success");
  }
  updateRegisterEnabled();
}

async function submitRegister() {
  registerBtn.disabled = true;
  setStatus("Registering\u2026", "neutral");

  try {
    const resp = await fetch("/api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: nameInput.value.trim(),
        external_id: idInput.value.trim(),
        image: capturedDataUrl,
      }),
    });
    const data = await resp.json();

    if (data.success) {
      setStatus(data.message, "ok");
      setFrameState("success");
      nameInput.value = "";
      idInput.value = "";
      capturedDataUrl = null;
      canvas.style.display = "none";
      video.style.display = "block";
      captureBtn.textContent = "Capture Photo";
    } else {
      setStatus(data.message, "err");
      setFrameState("error");
    }
  } catch (err) {
    setStatus("Network error \u2014 is the server running?", "err");
    setFrameState("error");
  }

  updateRegisterEnabled();
}

captureBtn.addEventListener("click", toggleCapture);
registerBtn.addEventListener("click", submitRegister);
nameInput.addEventListener("input", updateRegisterEnabled);
window.addEventListener("beforeunload", () => WebcamCapture.stop());

init();
