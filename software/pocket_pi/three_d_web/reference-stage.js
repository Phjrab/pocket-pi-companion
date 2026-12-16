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
  const output = canvas.getContext("2d");
  output.globalCompositeOperation = "copy";
  const room = document.getElementById("reference-room");
  const themes = new Set(["attic","christmas","garden","seaside"]);
  const photos = new Map();
  let requestedTheme = "classic", decodedRoom = null, displayedRoom = null;

  const tree = document.getElementById("reference-tree");
  const treeContext = tree.getContext("2d");
  let treeTools, treeAtlas, treeLoading = null, treeTimer = null;
  let treeVisible = false, treeAnimated = false, treeStarted = null, treeElapsed = 0;
  let treeLastFrame = -1, treeDraws = 0, treeWidth = 0, treeHeight = 0, treeBox;

  function updateTree() {
    const christmas = displayedRoom?.dataset.theme === "christmas";
    const visible = christmas && treeVisible;
    const now = performance.now();
    if (!(visible && treeAnimated && treeAtlas)) {
      if (treeStarted !== null) treeElapsed += (now-treeStarted)/1000;
      treeStarted = null;
      clearTimeout(treeTimer);
      treeTimer = null;
    }
    tree.hidden = !christmas || !treeAtlas;
    if (!visible) return;
    if (!treeAtlas) {
      if (!treeLoading) {
        treeLoading = import("./scene-tree.js").then(async tools => {
          treeAtlas = await tools.loadTreeAtlas();
          treeTools = tools;
          updateTree();
        }).catch(() => { treeLoading = null; });
      }
      return;
    }
    if (treeAnimated) treeStarted ??= now;
    const seconds = treeElapsed + (treeStarted === null ? 0 : (now-treeStarted)/1000);
    const frame = treeTools.treeFrame(seconds);
    const width = innerWidth, height = innerHeight;
    const resized = width !== treeWidth || height !== treeHeight;
    if (resized) {
      treeBox = treeTools.treeRect(width,height);
      tree.width = treeBox.width;
      tree.height = treeBox.height;
      tree.style.left = treeBox.x+"px";
      tree.style.top = treeBox.y+"px";
      treeContext.setTransform(1,0,0,1,-treeBox.x,-treeBox.y);
      treeWidth = width;
      treeHeight = height;
    }
    if (resized || frame !== treeLastFrame) {
      treeContext.clearRect(treeBox.x,treeBox.y,tree.width,tree.height);
      treeTools.drawTree(treeContext,treeAtlas,seconds,width,height);
      treeLastFrame = frame;
      treeDraws++;
    }
    if (treeAnimated && treeTimer === null) {
      treeTimer = setTimeout(() => {
        treeTimer = null;
        updateTree();
      }, (1-(seconds*12)%1)*1000/12 + 1);
    }
  }

  function setTreePlayback(visible, animated) {
    treeVisible = visible;
    treeAnimated = animated;
    updateTree();
  }

  function setTheme(name, redraw) {
    const theme = themes.has(name) ? name : "classic";
    if (theme === requestedTheme) return;
    requestedTheme = theme;
    function applyPhoto(image) {
      if (requestedTheme !== theme || image === decodedRoom) return;
      decodedRoom = image;
      if (image && displayedRoom) {
        room.replaceChildren(image);
        displayedRoom = image; // The opaque silhouette on the foreground is unchanged.
        updateTree();
      } else {
        redraw();
      }
    }
    if (theme === "classic") { applyPhoto(null); return; }
    if (!photos.has(theme)) {
      const image = new Image();
      image.alt = "";
      image.dataset.theme = theme;
      image.src = "./themes/" + theme + ".webp";
      photos.set(theme, image.decode().then(() => image).catch(() => {
        photos.delete(theme);
        return null;
      }));
    }
    photos.get(theme).then(applyPhoto);
  }
  const iframe = document.createElement("iframe");
  iframe.title = "Original creator export page";
  iframe.setAttribute("aria-hidden", "true");
  iframe.tabIndex = -1;

  let original, source, sourceContext, creatorPose, creatorBanner, creatorLetters;
  const columns = character === "usagi" ? 180 : 154;
  const cw = character === "usagi" ? 6 : 7, ch = character === "usagi" ? 10 : 12;
  const artTop = 96;
  let surface, decorations;

  // In all three hash-verified exports, banner is the final decoration before
  // the model ray-march. An intersected ink cell writes null (a black facial
  // mark); a ray that misses never writes. Keep these distinct, even between ears.
  function beforeSurface(grid, t) {
    creatorBanner(grid,t);
    decorations = grid.colours;
    surface ??= new Array(decorations.length);
    surface.fill(undefined);
    grid.colours = surface;
  }

  function paintRoomCharacter(grid) {
    const silhouette = new Path2D();
    for (let start=0; start<surface.length; start+=columns) {
      let run = -1;
      const y = artTop + (start/columns)*ch;
      for (let c=0; c<=columns; c++) {
        const colour = c < columns ? surface[start+c] : undefined;
        if (colour !== undefined) {
          decorations[start+c] = colour;
          if (run < 0) run = c;
        } else if (run >= 0) {
          silhouette.rect(run*cw,y,(c-run)*cw,ch);
          run = -1;
        }
      }
    }
    grid.colours = decorations;
    decorations = null;
    // draw() just filled the export with the creator's background colour.
    // Keep that opaque base only on model hits; its own letters and glow follow.
    sourceContext.clearRect(0,0,source.width,source.height);
    sourceContext.fill(silhouette);
    return creatorLetters(grid);
  }
  let lastFrame = null, firstFrameMs = null, error = null;
  let frames = 0, animationFrame = null, playing = false;
  let sourceMs = null, copyMs = null, lastAt = null, intervalMs = null;
  let playbackBase = 0, playbackAt = 0, lastStep = null, skippedFrames = 0;
  const started = performance.now();

  function renderFrame(index, companionPose = null) {
    if (!source) throw new Error("Original export page is not ready");
    if (!Number.isInteger(index) || index < 0 || index >= TOTAL) {
      throw new RangeError("Original ASCII frame must be an integer in [0, 419]");
    }
    const began = performance.now();
    // Swap only the pose for this synchronous draw. The creator still ray-marches
    // the same drawing, shades the letters and paints the original glow.
    if (companionPose) original.pose = () => companionPose;
    if (decodedRoom) {
      original.banner = beforeSurface;
      original.paintLetters = paintRoomCharacter;
    }
    try {
      original.frame(index);
    } finally {
      if (companionPose) original.pose = creatorPose;
      if (decodedRoom) {
        original.banner = creatorBanner;
        original.paintLetters = creatorLetters;
        decorations = null;
      }
    }
    const beforeCopy = performance.now();
    // The source has already composited its original letters and glow.
    output.drawImage(source, ...CROP, 0, 0, canvas.width, canvas.height);
    if (decodedRoom !== displayedRoom) {
      if (decodedRoom) room.replaceChildren(decodedRoom);
      else room.replaceChildren();
      displayedRoom = decodedRoom;
      updateTree();
    }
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
      error, theme: displayedRoom?.dataset.theme ?? "classic", treeFrame:treeLastFrame, treeDraws,
      sourceFps: FPS, totalFrames: TOTAL, frame: lastFrame, frames, skippedFrames,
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
        const poseHook = Object.getOwnPropertyDescriptor(original, "pose");
        if (typeof poseHook?.value !== "function" || !poseHook.writable) {
          throw new Error("Missing reviewed creator pose hook");
        }
        creatorPose = poseHook.value;
        creatorBanner = original.banner;
        creatorLetters = original.paintLetters;
        sourceContext = source.getContext("2d");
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

  window.pocketReferenceStage = Object.freeze({ ready, renderFrame, setTheme, setTreePlayback, poseAt: index => creatorPose(index / FPS), setPlaying, diagnostics });
  ready.catch(() => {}); // The host can inspect diagnostics even after a failed load.
})();
