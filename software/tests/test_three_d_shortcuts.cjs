// Exercise the actual browser listener, including the separate animation dialog.
const fs = require('fs'), assert = require('assert');
const source = fs.readFileSync('software/pocket_pi/three_d_web/app.js', 'utf8');
const listener = source.slice(source.indexOf(" window.addEventListener('keydown'"), source.indexOf(" window.addEventListener('pagehide'"));
let handle;
const events=[];
new Function('window','postEvent',listener)({addEventListener(type, callback){assert.equal(type,'keydown');handle=callback;}}, type=>events.push(type));
for(const [key,modifiers,expected] of [
 ['Enter',{},'chat'], ['Enter',{shiftKey:true},'animation_request'],
 ['F11',{},'fullscreen'], ['Escape',{},'escape'], ['q',{ctrlKey:true},'quit_app'],
 ['Tab',{},'next'], [' ',{},'listen'], ['t',{},'tilt_demo'], ['d',{},'dark_demo'], ['l',{},'light_demo'],
]){
 let prevented=false;
 handle({key,...modifiers,preventDefault(){prevented=true;}});
 assert.equal(events.at(-1),expected);assert(prevented);
}
const count=events.length;
handle({key:'Enter',repeat:true,preventDefault(){}});assert.equal(events.length,count);
console.log('PASS browser shortcuts preserve Enter, Shift+Enter, fullscreen, cancellation and app quit');
