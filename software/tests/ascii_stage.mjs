import test from "node:test";
import assert from "node:assert/strict";
import {parseAsciiStage, frameAt} from "../pocket_pi/web/static/tools/ascii-stage.mjs";

const rows=Array(8).fill("!".repeat(16)), colors=Array(8).fill("0".repeat(16));
const fixture=()=>({version:1,palette:["#000000"],frames:[{ms:50,rows:[...rows],colors:[...colors]},{ms:160,rows:[...rows],colors:[...colors]}]});

test("source timing and loop are independent of audio note intervals", () => {
    const a=parseAsciiStage(fixture());
    assert.deepEqual(a.starts,[0,50,210]);
    assert.deepEqual([0,49,50,209,210,259,260].map(t=>frameAt(a.starts,t)),[0,0,1,1,0,0,1]);
});
test("reject malformed dimensions, unsupported palette, and frame times", () => {
    for(const tweak of [
        a=>{ a.frames[0].ms=0; },
        a=>{ a.frames[0].colors[0]="1".repeat(16); },
        a=>{ a.frames[1].rows[0]="x"; },
        a=>{ a.frames[1].rows[0]="☆".repeat(16); },
        a=>{ a.palette=["red"]; },
    ]) {
        const a=fixture();
        tweak(a);
        assert.throws(()=>parseAsciiStage(a));
    }
});
