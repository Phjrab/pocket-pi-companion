// Palette-indexed printable ASCII frames. Timings follow source frames exactly.
export function parseAsciiStage(data) {
    const fail = () => { throw new Error("아스키 무대 데이터 형식이 맞지 않아요."); };
    if (!data || typeof data !== "object" || data.version !== 1) fail();
    const {frames, palette} = data;
    if (!Array.isArray(frames) || !frames.length || frames.length > 1200 ||
        !Array.isArray(palette) || !palette.length || palette.length > 32 ||
        palette.some(color => typeof color !== "string" || !/^#[0-9a-f]{6}$/i.test(color))) fail();
    const height = frames[0]?.rows?.length, width = frames[0]?.rows?.[0]?.length;
    if (!Number.isInteger(height) || height < 8 || height > 64 ||
        !Number.isInteger(width) || width < 16 || width > 176 ||
        width * height * frames.length > 2_000_000) fail();
    const starts = [0];
    for (const frame of frames) {
        const {rows, colors, ms} = frame ?? {};
        if (!Array.isArray(rows) || rows.length !== height || !Array.isArray(colors) || colors.length !== height ||
            !Number.isInteger(ms) || ms < 10 || ms > 60000) fail();
        for (let y = 0; y < height; y++) {
            if (typeof rows[y] !== "string" || rows[y].length !== width || /[^ -~]/.test(rows[y]) ||
                typeof colors[y] !== "string" || colors[y].length !== width || /[^0-9a-v]/.test(colors[y]) ||
                [...colors[y]].some(color => parseInt(color,32) >= palette.length)) fail();
        }
        starts.push(starts.at(-1) + ms);
    }
    return {frames,palette,width,height,starts};
}
export function frameAt(starts, elapsed) {
    const time=Math.max(0,elapsed) % starts.at(-1);
    let low=0, high=starts.length-1;
    while (low+1<high) {
        const mid=(low+high)>>1;
        if (starts[mid]>time) high=mid;
        else low=mid;
    }
    return low;
}
export function mountAscii(canvas, art, reduced = false) {
    const ctx=canvas.getContext("2d"), font="bold 14px monospace";
    ctx.font=font;
    const cellWidth=ctx.measureText("M").width, cellHeight=14, pad=16;
    const width=canvas.width=Math.ceil(art.width*cellWidth)+pad*2;
    const height=canvas.height=art.height*cellHeight+pad*2;
    // Reuse rasterized frames for short loops; bound memory for large user uploads.
    const cache = width * height * 4 * art.frames.length <= 64 * 1024 * 1024 ? [] : null;
    let last=-1;
    const draw=(elapsed=0)=>{
        const index=reduced ? 0 : frameAt(art.starts, elapsed);
        if(index===last) return;
        last=index;
        canvas.dataset.asciiFrame=String(index);
        if (cache?.[index]) {
            ctx.drawImage(cache[index], 0, 0);
            return;
        }
        ctx.fillStyle="#f8f3e8"; ctx.fillRect(0,0,width,height);
        ctx.font=font; ctx.textBaseline="top";
        const {rows,colors}=art.frames[index];
        rows.forEach((row,y) => {
            let start=0;
            for(let x=1;x<=row.length;x++) {
                if(x<row.length && colors[y][x]===colors[y][start]) continue;
                const text=row.slice(start,x);
                if(text.trim()){
                    ctx.fillStyle=art.palette[parseInt(colors[y][start],32)];
                    ctx.fillText(text,pad+start*cellWidth,pad+y*cellHeight);
                }
                start=x;
            }
        });
        if (cache) {
            const copy = canvas.ownerDocument.createElement("canvas");
            copy.width = width;
            copy.height = height;
            copy.getContext("2d").drawImage(canvas, 0, 0);
            cache[index] = copy;
        }
    };
    draw();
    return draw;
}
