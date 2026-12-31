(() => {
  const scan = document.querySelector('#scan');
  if (!scan) return;
  const dialog = document.querySelector('dialog');
  const video = dialog.querySelector('video');
  const status = dialog.querySelector('[role=status]');
  let generation = 0;
  function stop() {
    generation++;
    video.srcObject?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    video.hidden = true;
  }
  dialog.addEventListener('close', stop);
  window.addEventListener('pagehide', stop);
  scan.onclick = async () => {
    dialog.showModal();
    const run = ++generation;
    status.textContent = 'Starting your camera…';
    try {
      const reader = new BarcodeDetector({formats:['qr_code']});
      const stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}}});
      if (run !== generation) return stream.getTracks().forEach(track => track.stop());
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      status.textContent = 'Point your camera at the class QR or enter the code below.';
      while (run === generation) {
        const found = await reader.detect(video);
        if (run !== generation) return;
        for (const item of found) {
          let url;
          try { url = new URL(item.rawValue); } catch { continue; }
          if (url.origin === location.origin && /^\/join\/[a-z0-9]{6}$/i.test(url.pathname)) {
            stop();
            location.assign(url.pathname);
            return;
          }
          status.textContent = 'Use a class check-in QR from this website.';
        }
        await new Promise(resolve => setTimeout(resolve,250));
      }
    } catch {
      if (run !== generation) return;
      stop();
      status.textContent = 'In-page scanning is unavailable. Scan with your phone camera or enter the class code below.';
    }
  };
})();
