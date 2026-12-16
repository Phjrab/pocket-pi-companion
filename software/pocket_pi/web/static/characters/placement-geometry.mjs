export function canvasArtBox(canvas, contain = false) {
    const box = canvas.getBoundingClientRect();
    if (!contain) return box;
    const scale = Math.min(box.width / canvas.width, box.height / canvas.height);
    const width = canvas.width * scale, height = canvas.height * scale;
    const left = box.left + (box.width - width) / 2, top = box.top + (box.height - height) / 2;
    return {left, top, width, height, right: left + width, bottom: top + height};
}

export function offsetBox(box, x, y) {
    return {left: box.left + x, top: box.top + y, right: box.right + x, bottom: box.bottom + y};
}

export function canvasHit(canvas, x, y, {portrait = false} = {}) {
    const box = canvasArtBox(canvas, portrait);
    if (x < box.left || x >= box.right || y < box.top || y >= box.bottom) return null;
    const {width, height} = canvas;
    const px = (x - box.left) * width / box.width, py = (y - box.top) * height / box.height;
    const pixels = canvas.getContext("2d").getImageData(0, 0, width, height).data;
    let left = width, right = 0, top = height, bottom = 0, hit = false;
    for (let row = 0, i = 0; row < height; row++) {
        for (let col = 0; col < width; col++, i += 4) {
            if (pixels[i + 3] < 90) continue;
            const red = pixels[i], green = pixels[i + 1], blue = pixels[i + 2];
            // The reviewed renderer also draws a floor shadow and an astronaut's fixed stars.
            if (portrait ? Math.max(red, green, blue) < 115 :
                (Math.abs(red - 50) + Math.abs(green - 77) + Math.abs(blue - 94) < 7) ||
                (Math.abs(red - 232) + Math.abs(green - 215) + Math.abs(blue - 168) < 7)) continue;
            if (Math.abs(col - px) <= 4 && Math.abs(row - py) <= 4) hit = true;
            left = Math.min(left, col); right = Math.max(right, col + 1);
            top = Math.min(top, row); bottom = Math.max(bottom, row + 1);
        }
    }
    if (!hit) return null;
    return {left: box.left + left * box.width / width, right: box.left + right * box.width / width,
        top: box.top + top * box.height / height, bottom: box.top + bottom * box.height / height};
}

export function spriteHit(sprite, x, y) {
    if (!sprite.getClientRects().length) return null;
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity, hit = false;
    for (const row of sprite.querySelectorAll(".sprite-row")) {
        if (Number(row.ownerDocument.defaultView.getComputedStyle(row).opacity) < .15) continue;
        for (const glyph of row.children) {
            const box = glyph.getBoundingClientRect();
            if (!box.width || !box.height) continue;
            if (x >= box.left && x < box.right && y >= box.top && y < box.bottom) hit = true;
            left = Math.min(left, box.left); right = Math.max(right, box.right);
            top = Math.min(top, box.top); bottom = Math.max(bottom, box.bottom);
        }
    }
    return hit ? {left, top, right, bottom} : null;
}
