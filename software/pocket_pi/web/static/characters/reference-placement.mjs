import {canvasArtBox, canvasHit} from "./placement-geometry.mjs";

// The reviewed exports draw floor, hearts and banner before ray-marching the model.
// Observe only the model cells. In the opaque classic scene the same cells can be
// relocated before the original glyph and glow passes, leaving its background in place.
export function referencePlacement(canvas, original, stage, character, isClassic, isAnimated) {
    if (typeof original?.render !== "function" || typeof original.banner !== "function" ||
        typeof original.put !== "function") return null;
    const usagi = character === "usagi";
    const columns = usagi ? 180 : 154, rows = usagi ? 111 : 93;
    const cellWidth = usagi ? 6 : 7, cellHeight = usagi ? 10 : 12;
    const artTop = 96 - 80; // Grid position minus the presentation's top crop.
    const cells = new Uint8Array(columns * rows);
    const nativeRender = original.render;
    const nativeLetters = original.paintLetters;
    let active = false, bounds, pose, renderedClassic, drawRequest;
    let classicX = 0, classicY = 0, paintedX = 0, paintedY = 0;

    function measure(time) {
        cells.fill(0);
        const banner = original.banner, put = original.put;
        const classic = original.paintLetters === nativeLetters;
        const positionCells = classic && isClassic();
        const dx = positionCells ? classicX : 0, dy = positionCells ? classicY : 0;
        let left = columns, top = rows, right = -1, bottom = -1;
        original.banner = (grid, at) => {
            banner(grid, at);
            original.put = (target, col, row, letter, color) => {
                col += dx; row += dy;
                if (col < 0 || col >= columns || row < 0 || row >= rows) return;
                cells[row * columns + col] = 1;
                left = Math.min(left, col); right = Math.max(right, col);
                top = Math.min(top, row); bottom = Math.max(bottom, row);
                put(target, col, row, letter, color);
            };
        };
        try {
            const grid = nativeRender(time);
            pose = grid.pose;
            bounds = right < 0 ? null : {left, top, right, bottom};
            renderedClassic = classic;
            paintedX = dx; paintedY = dy;
            return grid;
        } finally {
            original.banner = banner;
            original.put = put;
        }
    }

    function drawCurrent() {
        const {frame} = stage.diagnostics();
        if (Number.isInteger(frame)) stage.renderFrame(frame, pose);
    }

    function deactivate(redraw) {
        if (!active) return;
        active = false;
        cancelAnimationFrame(drawRequest);
        drawRequest = null;
        original.render = nativeRender;
        if (redraw && isClassic() && (paintedX || paintedY)) drawCurrent();
        bounds = pose = renderedClassic = undefined;
        classicX = classicY = paintedX = paintedY = 0;
    }

    function setActive(value) {
        if (!value) {
            deactivate(true);
        } else if (!active) {
            active = true;
            original.render = measure;
            if (!isAnimated()) drawCurrent();
        }
    }

    function move(x, y) {
        const classic = isClassic();
        canvas.style.translate = !classic && (x || y) ? `${x}px ${y}px` : "";
        if (!classic) {
            classicX = classicY = 0;
            return;
        }
        if (!active) return;
        const box = canvasArtBox(canvas, true);
        if (!box.width || !box.height) return;
        classicX = Math.round(x * canvas.width / box.width / cellWidth);
        classicY = Math.round(y * canvas.height / box.height / cellHeight);
        if (drawRequest != null || (classicX === paintedX && classicY === paintedY)) return;
        drawRequest = requestAnimationFrame(() => {
            drawRequest = null;
            if (isClassic() && (classicX !== paintedX || classicY !== paintedY)) {
                drawCurrent();
            }
        });
    }

    function hit(x, y, expectedClassic) {
        // A just-requested photo can still be decoding while the opaque frame is on screen.
        if (canvas.ownerDocument.defaultView.getComputedStyle(canvas).visibility !== "visible") return null;
        const mode = renderedClassic ?? !canvas.ownerDocument.getElementById("reference-room").firstElementChild;
        if (mode !== expectedClassic) return null;
        const box = canvasArtBox(canvas, true);
        if (!box.width || !box.height) return null;
        const sx = box.width / canvas.width, sy = box.height / canvas.height;
        const travel = mode ? {left: box.left, right: box.left + columns * cellWidth * sx,
            top: box.top + artTop * sy, bottom: box.top + (artTop + rows * cellHeight) * sy} : null;
        if (!bounds) {
            const visible = canvasHit(canvas, x, y, {portrait: true});
            return visible ? {bounds: visible, travel} : null;
        }
        const col = Math.floor((x - box.left) / sx / cellWidth);
        const row = Math.floor(((y - box.top) / sy - artTop) / cellHeight);
        if (col < 0 || col >= columns || row < 0 || row >= rows || !cells[row * columns + col]) return null;
        return {
            bounds: {left: box.left + bounds.left * cellWidth * sx, right: box.left + (bounds.right + 1) * cellWidth * sx,
                top: box.top + (artTop + bounds.top * cellHeight) * sy,
                bottom: box.top + (artTop + (bounds.bottom + 1) * cellHeight) * sy},
            travel,
        };
    }

    return {hit, move, setActive, close() { deactivate(false); }};
}
