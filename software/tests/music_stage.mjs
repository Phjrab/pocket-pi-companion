import assert from "node:assert/strict";
import test from "node:test";
import {fillPreview, maxScoreBytes, noteIndex, noteStarts, parseScore, shapePreviewGain} from "../pocket_pi/web/static/tools/music-stage.mjs";

test("import preserves notes and rests, trims the title, and drops unused keys", () => {
    const notes = [[60, 40], [0, 10000], [84, 240]];
    assert.deepEqual(parseScore(JSON.stringify({title: " 내 곡 ", notes, flag: 42})), {title: "내 곡", notes});
    assert.equal(maxScoreBytes, 4 * 1024 * 1024);
});

test("score rejects invalid shapes and out-of-range values", () => {
    for (const payload of [null, {}, {title: ""}, {title: "A".repeat(81), notes: [[60, 40]]},
        {title: "A", notes: [[47,40]]}, {title: "A", notes: [[0,39]]}, {title:"A",notes:[[0,10001]]},
        {title: "A", notes: [[60,50,1]]}, {title: "A", notes: [[60,"50"]]},
        {title: "A", notes: Array.from({length:4097},()=>[60,40])}]) {
        assert.throws(() => parseScore(JSON.stringify(payload)));
    }
});

test("accept exactly ten minutes, not a full additional note", () => {
    const notes = Array.from({length:60}, () => [60,10000]);
    assert.equal(parseScore(JSON.stringify({title:"A",notes})).notes.length,60);
    assert.throws(() => parseScore(JSON.stringify({title:"A",notes:[...notes,[0,40]]})));
});

test("timeline transitions at exact boundaries and includes rests", () => {
    const starts = noteStarts([[60, 200],[0, 80],[64, 220]]);
    assert.deepEqual(starts, [0, 200, 280, 500]);
    for (const [ms,index] of [[-1,-1],[0,0],[199.99,0],[200,1],[280,2],[500,-1]]) {
        assert.equal(noteIndex(starts,ms),index);
    }
});

test("preview schedules bounded-ahead tones and drops elapsed on delayed callback", () => {
    const notes = Array.from({length:2000}, (_,index) => ({start:index*200,length:180,pitch:60}));
    const calls = [];
    const play = (...args) => calls.push(args);
    const cursor = fillPreview(notes,0,0,140,play);
    assert.equal(cursor,1);
    assert.deepEqual(calls,[[60,0,180]]);
    assert.equal(fillPreview(notes,cursor,515,140,play),4);
    assert.deepEqual(calls,[[60,0,180],[60,515,65],[60,600,180]]);
});

test("gentle audition schedules an ordered attack, hold and release for short notes", () => {
    const calls=[];
    const param=Object.fromEntries(["setValueAtTime","linearRampToValueAtTime","exponentialRampToValueAtTime"]
        .map(name=>[name,(value,time)=>calls.push({name,value,time})]));
    shapePreviewGain(param,1,.036);
    assert.equal(calls.length,4);
    assert.equal(calls[0].value,.0001);
    assert.equal(calls.at(-1).time,1.036);
    assert.equal(calls.at(-1).value,.0001);
    assert.ok(calls.every(({value,time},i)=>value>0 && (!i || time>calls[i-1].time)));
});
