document.addEventListener('DOMContentLoaded', () => {
  const startBtn = document.getElementById('start-scanner-btn');
  const stopBtn = document.getElementById('stop-scanner-btn');
  const statusEl = document.getElementById('scan-status');
  const readerEl = document.getElementById('qr-reader');
  if (!startBtn || !readerEl) return;

  let scanner = null;
  let lastScanned = '';
  let lastScanAt = 0;

  const submitToken = async (token) => {
    const now = Date.now();
    if (token === lastScanned && now - lastScanAt < 4000) return;
    lastScanned = token;
    lastScanAt = now;

    statusEl.style.color = '#C6FF00';
    statusEl.textContent = `Verifying ${token}...`;

    try {
      const res = await fetch(window.FITCORE_CHECKIN_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          'X-CSRFToken': window.FITCORE_CSRF_TOKEN,
        },
        body: JSON.stringify({ qr_token: token }),
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        statusEl.style.color = '#C6FF00';
        statusEl.textContent = data.message;
      } else {
        statusEl.style.color = '#FF4D4D';
        statusEl.textContent = data.error || 'Check-in failed.';
      }
    } catch (err) {
      statusEl.style.color = '#FF4D4D';
      statusEl.textContent = 'Network error verifying QR pass.';
    }
  };

  startBtn.addEventListener('click', async () => {
    if (typeof Html5Qrcode === 'undefined') {
      statusEl.textContent = 'QR library failed to load. Use manual token input.';
      return;
    }
    if (!scanner) scanner = new Html5Qrcode('qr-reader');
    try {
      await scanner.start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 240, height: 240 } },
        (decodedText) => submitToken(decodedText.trim()),
        () => {}
      );
      statusEl.textContent = 'Camera active — point at member QR pass.';
    } catch (err) {
      statusEl.style.color = '#FF4D4D';
      statusEl.textContent = 'Camera access denied or unavailable. Use manual token entry.';
    }
  });

  if (stopBtn) {
    stopBtn.addEventListener('click', async () => {
      if (scanner && scanner.isScanning) {
        await scanner.stop();
        statusEl.textContent = 'Camera stopped.';
      }
    });
  }
});
