/* Shared webcam start/stop/capture helper. */
const WebcamCapture = {
  stream: null,

  async start(videoEl) {
    this.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
      audio: false,
    });
    videoEl.srcObject = this.stream;
    await videoEl.play();
  },

  stop() {
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
  },

  /** Draws the current video frame to canvasEl and returns a JPEG data URL. */
  captureDataUrl(videoEl, canvasEl) {
    canvasEl.width = videoEl.videoWidth;
    canvasEl.height = videoEl.videoHeight;
    canvasEl.getContext("2d").drawImage(videoEl, 0, 0);
    return canvasEl.toDataURL("image/jpeg", 0.9);
  },

  describeError(err) {
    if (err && err.name === "NotAllowedError") {
      return "Camera access was denied. Allow camera access in your browser and reload.";
    }
    if (err && err.name === "NotFoundError") {
      return "No camera was found on this device.";
    }
    if (location.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(location.hostname)) {
      return "Camera access needs HTTPS (or localhost). Serve this app over HTTPS in production.";
    }
    return "Could not access the camera: " + (err && err.message ? err.message : "unknown error");
  },
};
