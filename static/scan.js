document.addEventListener("DOMContentLoaded", function () {
  const video = document.getElementById("video");
  const canvas = document.getElementById("canvas");
  const statusText = document.getElementById("status");
  const context = canvas.getContext("2d");
  let isProcessing = false;

  // 🔧 Ambil kamera yang dipilih dari localStorage
  const selectedDeviceId = localStorage.getItem("selectedCameraId");

  navigator.mediaDevices.getUserMedia({
    video: selectedDeviceId ? { deviceId: { exact: selectedDeviceId } } : true
  })
  .then(stream => {
    video.srcObject = stream;
  })
  .catch(err => {
    alert("🚫 Kamera tidak bisa diakses: " + err.message);
  });

  function scanWajah() {
    if (isProcessing) return;
    isProcessing = true;

    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const imageData = canvas.toDataURL("image/jpeg");

    fetch("/scan/process", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ image: imageData })
    })
    .then(res => res.json())
    .then(data => {
      if (data.status === 'success') {
        statusText.innerText = `✅ ${data.nama} berhasil presensi`;
        statusText.style.color = 'green';

        const greeting = `Hai ${data.nama_panggilan}`;
        const utterance = new SpeechSynthesisUtterance(greeting);
        utterance.lang = 'id-ID';
        window.speechSynthesis.speak(utterance);
      } else {
        statusText.innerText = "❌ Wajah tidak dikenali. Ulangi.";
        statusText.style.color = 'red';
      }
    })
    .catch(err => {
      statusText.innerText = "❌ Terjadi kesalahan.";
      statusText.style.color = 'red';
      console.error("Scan error:", err);
    })
    .finally(() => {
      isProcessing = false;
    });
  }

  setInterval(scanWajah, 3000);
});
