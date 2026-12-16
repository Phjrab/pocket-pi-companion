// Both browser stages use the same perspective-projected ASCII frames as Pillow.
let pending;

export function loadTreeAtlas() {
  if (!pending) {
    const image = new Image();
    image.src = new URL('./themes/tree-spin.webp', import.meta.url).href;
    pending = image.decode().then(() => image).catch(error => {
      pending = null;
      throw error;
    });
  }
  return pending;
}

export function treeFrame(seconds) {
  return Math.floor(Math.max(0, seconds) * 12) % 96;
}

export function treeRect(w, h) {
  const height = Math.max(1, Math.round(Math.min(h * .84, w * .35 * 1.25)));
  return {x: Math.round(w * .025), y: Math.round(h * .89) - height,
    width: Math.max(1, Math.round(height * .8)), height};
}

export function drawTree(ctx, image, seconds, viewportWidth, viewportHeight) {
  const frame = treeFrame(seconds);
  const rect = treeRect(viewportWidth, viewportHeight);
  ctx.drawImage(image, (frame % 12)*256, Math.floor(frame/12)*320, 256, 320,
    rect.x, rect.y, rect.width, rect.height);
}
