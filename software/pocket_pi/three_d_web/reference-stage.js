"use strict";

(() => {
  const character = document.body.dataset.character;
  const names = { chiikawa: "Chiikawa", hachiware: "Hachiware", usagi: "Usagi" };
  if (!Object.hasOwn(names, character)) throw new Error("Unsupported original ASCII character");
  document.title = `Original ${names[character]} ASCII · miya__dev`;
  const FPS = 30;
  const TOTAL = 420;
  const CROP = Object.freeze([0, 80, 1080, 1152]);
  const canvas = document.getElementById("reference-art");
  canvas.setAttribute("aria-label", `${names[character]} ASCII animation by miya__dev`);
  const output = canvas.getContext("2d", { alpha: false });
  const iframe = document.createElement("iframe");
  iframe.title = "Original creator export page";
  iframe.setAttribute("aria-hidden", "true");
  iframe.tabIndex = -1;

  let original, source;
  let lastFrame = null, firstFrameMs = null, error = null;
  let frames = 0, animationFrame = null, playing = false;
  let sourceMs = null, copyMs = null, lastAt = null, intervalMs = null;
  let playbackBase = 0, playbackAt = 0, lastStep = null, skippedFrames = 0;
  const started = performance.now();

  function renderFrame(index) {
    if (!source) throw new Error("Original export page is not ready");
    if (!Number.isInteger(index) || index < 0 || index >= TOTAL) {
      throw new RangeError("Original ASCII frame must be an integer in [0, 419]");
    }
    const began = performance.now();
    original.frame(index);
    const beforeCopy = performance.now();
    // The source has already composited its original letters and glow.
    output.drawImage(source, ...CROP, 0, 0, canvas.width, canvas.height);
    const now = performance.now();
    sourceMs = beforeCopy - began;
    copyMs = now - beforeCopy;
    intervalMs = lastAt === null ? null : now - lastAt;
    lastAt = now;
    lastFrame = index;
    frames += 1;
    if (firstFrameMs === null) firstFrameMs = now - started;
    return diagnostics();
  }

  function tick(now) {
    if (!playing) return;
    try {
      const step = Math.floor(Math.max(0, now - playbackAt) * FPS / 1000) + playbackBase;
      if (step !== lastStep) {
        if (lastStep !== null) skippedFrames += Math.max(0, step - lastStep - 1);
        lastStep = step;
        renderFrame(step % TOTAL);
      }
      animationFrame = requestAnimationFrame(tick);
    } catch (failure) {
      playing = false;
      animationFrame = null;
      error = String(failure);
    }
  }

  function setPlaying(enabled) {
    if (typeof enabled !== "boolean") throw new TypeError("Expected a boolean");
    if (!source) throw new Error("Original export page is not ready");
    if (playing === enabled) return;
    playing = enabled;
    if (enabled) {
      playbackBase = lastFrame ?? 0;
      playbackAt = performance.now();
      lastStep = playbackBase;
      animationFrame = requestAnimationFrame(tick);
    } else {
      cancelAnimationFrame(animationFrame);
      animationFrame = null;
    }
  }

  function diagnostics() {
    return { character, ready: firstFrameMs !== null && error === null,
      error, sourceFps: FPS, totalFrames: TOTAL, frame: lastFrame, frames, skippedFrames,
      firstFrameMs, sourceMs, copyMs, intervalMs, playing, displayDecorations: 'disabled',
      canvasSize: [canvas.width, canvas.height] };
  }

  const ready = new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      error = "Original ASCII page did not load";
      reject(new Error(error));
    }, 15000);
    iframe.addEventListener("load", async () => {
      try {
        if (error !== null) return;
        original = iframe.contentWindow;
        const page = iframe.contentDocument;
        if (!page || typeof original.frame !== "function" || original.TOTAL_FRAMES !== TOTAL) {
          throw new Error("Missing reviewed creator export API");
        }
        source = page.getElementById("stage");
        if (!source || source.width !== 1080 || source.height !== 1920) {
          throw new Error("Unexpected original canvas dimensions");
        }
        await page.fonts.ready;
        if (error !== null) return;
        // Only the presentation iframe is adjusted. The exact source bytes,
        // frame export, render, paintLetters and glow composition stay intact.
        for (const name of ["paintHud", "paintPanel"]) {
          const binding = Object.getOwnPropertyDescriptor(original, name);
          if (typeof binding?.value !== "function" || !binding.writable) {
            throw new Error(`Original presentation hook ${name} is not writable`);
          }
          original[name] = () => {};
        }
        renderFrame(0);
        resolve(diagnostics());
      } catch (failure) {
        error = String(failure);
        reject(failure);
      } finally {
        clearTimeout(timer);
      }
    }, { once: true });
    iframe.src = `../reference/${character}/index.html?export`;
    document.body.appendChild(iframe);
  });

  window.pocketReferenceStage = Object.freeze({ ready, renderFrame, setPlaying, diagnostics });
  ready.catch(() => {}); // The host can inspect diagnostics even after a failed load.
})();
