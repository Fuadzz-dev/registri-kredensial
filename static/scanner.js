const startButton = document.querySelector("#mulai-scan");
const stopButton = document.querySelector("#hentikan-scan");
const scanner = document.querySelector("#pemindai");
const video = document.querySelector("#kamera");
const status = document.querySelector("#status-scan");
const uploadInput = document.querySelector("#unggah-qr");
const credentialInput = document.querySelector("#id");
const verifyForm = document.querySelector("#form-periksa");

if (startButton && stopButton && scanner && video && status && uploadInput && credentialInput && verifyForm) {
  let cameraStream = null;
  let detector = null;
  let scanActive = false;
  let detecting = false;
  let lastScanAt = 0;
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });

  function stopCamera() {
    scanActive = false;
    if (cameraStream) {
      cameraStream.getTracks().forEach((track) => track.stop());
      cameraStream = null;
    }
    video.pause();
    video.srcObject = null;
    video.hidden = true;
    stopButton.hidden = true;
  }

  function getCredentialId(value) {
    const content = value.trim();
    try {
      const scannedUrl = new URL(content);
      const match = scannedUrl.pathname.match(/\/verifikasi\/([^/]+)\/?$/);
      return match ? decodeURIComponent(match[1]) : null;
    } catch {
      return content && !/[\s/]/.test(content) ? content : null;
    }
  }

  async function decodeImage(source, width, height) {
    if (detector) {
      const codes = await detector.detect(source);
      return codes[0]?.rawValue;
    }
    if (typeof window.jsQR !== "function") {
      throw new Error("Pemindai QR tidak dapat dimuat. Periksa koneksi internet.");
    }

    const scale = Math.min(1, 1600 / Math.max(width, height));
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    const image = context.getImageData(0, 0, canvas.width, canvas.height);
    return window.jsQR(image.data, image.width, image.height, {
      inversionAttempts: "dontInvert",
    })?.data;
  }

  function verifyScannedValue(rawValue) {
    const credentialId = getCredentialId(rawValue);
    if (!credentialId) {
      status.textContent = "QR tidak berisi ID kredensial yang dikenali. Coba gambar QR dokumen yang benar.";
      return false;
    }

    stopCamera();
    credentialInput.value = credentialId;
    verifyForm.requestSubmit();
    return true;
  }

  async function scanFrame() {
    if (!scanActive) return;
    requestAnimationFrame(scanFrame);
    const scanInterval = detector ? 100 : 250;
    if (detecting || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA
      || performance.now() - lastScanAt < scanInterval) return;

    detecting = true;
    lastScanAt = performance.now();
    try {
      let rawValue;
      if (detector) {
        const codes = await detector.detect(video);
        rawValue = codes[0]?.rawValue;
      } else {
        rawValue = await decodeImage(video, video.videoWidth, video.videoHeight);
      }
      if (!scanActive || !rawValue) return;

      verifyScannedValue(rawValue);
    } catch (error) {
      status.textContent = `Pemindaian gagal: ${error.message || "terjadi kesalahan pada kamera."}`;
      stopCamera();
    } finally {
      detecting = false;
    }
  }

  startButton.addEventListener("click", async () => {
    scanner.hidden = false;
    status.textContent = "";

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      status.textContent = "Kamera tidak tersedia. Buka halaman melalui HTTPS atau localhost, atau masukkan ID secara manual.";
      return;
    }
    if (!("BarcodeDetector" in window) && typeof window.jsQR !== "function") {
      status.textContent = "Pemindai QR tidak dapat dimuat. Periksa koneksi internet atau masukkan ID secara manual.";
      return;
    }

    try {
      detector = "BarcodeDetector" in window
        ? new BarcodeDetector({ formats: ["qr_code"] })
        : null;
      cameraStream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" } },
      });
      video.srcObject = cameraStream;
      video.hidden = false;
      await video.play();
      scanActive = true;
      stopButton.hidden = false;
      status.textContent = "Arahkan kamera ke QR pada dokumen.";
      requestAnimationFrame(scanFrame);
    } catch (error) {
      stopCamera();
      const message = error.name === "NotAllowedError"
        ? "Izin kamera ditolak. Izinkan akses kamera di browser lalu coba lagi."
        : error.name === "NotFoundError"
          ? "Kamera tidak ditemukan pada perangkat ini."
          : `Kamera tidak dapat digunakan: ${error.message || "terjadi kesalahan."}`;
      status.textContent = message;
    }
  });

  uploadInput.addEventListener("change", async () => {
    const file = uploadInput.files?.[0];
    if (!file) return;

    scanner.hidden = false;
    stopCamera();
    status.textContent = "Memindai gambar QR...";

    let image;
    try {
      if (!file.type.startsWith("image/")) {
        status.textContent = "Pilih file gambar untuk memindai QR.";
        return;
      }

      detector = "BarcodeDetector" in window
        ? new BarcodeDetector({ formats: ["qr_code"] })
        : null;
      image = await createImageBitmap(file);
      const rawValue = await decodeImage(image, image.width, image.height);
      if (!rawValue) {
        status.textContent = "QR tidak ditemukan pada gambar. Pilih gambar yang lebih jelas dan coba lagi.";
        return;
      }
      verifyScannedValue(rawValue);
    } catch (error) {
      status.textContent = `Gambar tidak dapat dipindai: ${error.message || "terjadi kesalahan."}`;
    } finally {
      image?.close();
      uploadInput.value = "";
    }
  });

  stopButton.addEventListener("click", () => {
    stopCamera();
    status.textContent = "Pemindaian dihentikan.";
  });
}
