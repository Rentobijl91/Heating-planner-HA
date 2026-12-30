"use strict";
const assert=require("node:assert/strict"),vm=require("node:vm");
const source=require("node:fs").readFileSync(__dirname+"/web/app.js","utf8");
const fields={};
function node(tag,text){return {textContent:text,children:[],append(...items){this.children.push(...items);this.firstChild=this.children[0]},replaceChildren(){this.children=[]},setAttribute(){},focus(){},showModal(){this.open=true},close(){this.open=false}}}
const $=id=>fields[id]??=node();
const draft={window:"",batteries:["sensor.used"]};
const sensors=[
 {name:"Apple TV Slaapkamer",entity:"binary_sensor.keyboard",kind:"window"},
 {name:"Achterdeur",entity:"binary_sensor.test",kind:"window"},
 {name:"Raam Júlia",entity:"binary_sensor.contact_37",kind:"window"},
 {name:"Bewegingssensor hal Openen",entity:"binary_sensor.motion",kind:"window",device_class:"opening"},
 {name:"X1",entity:"binary_sensor.x_1",kind:"window"},
 {name:"Andere",entity:"sensor.used",kind:"percent"},
 {name:"Andere",entity:"sensor.other",kind:"percent"},
 {name:"Tado Julia",entity:"binary_sensor.low",kind:"low"}];
let edits=0;
const ctx=vm.createContext({node,$,state:{sensors},draft,mark(){edits++},renderLinks(){},zoneLabel:()=>"Slaapkamer Julia"});
vm.runInContext(source.slice(source.indexOf("function sensorText("),source.indexOf("function renderLinks(")),ctx);
const results=()=>$("sensorResults").children;
function search(value){$("sensorSearch").value=value;$("sensorSearch").oninput()}
$("windowSensor").onclick();
assert.equal(results().length,2);
assert.equal(results()[0].firstChild.textContent,"Raam Júlia");
$("sensorAll").checked=true;$("sensorAll").onchange();assert.equal(results().length,5);
$("sensorAll").checked=false;
search("binary_sensor.x_1");assert.equal(results().length,1);
search("onvindbaar");assert.equal(results().length,0);
$("sensorClose").onclick();assert.equal(edits,0);
$("windowSensor").onclick();search("julia RAAM");results()[0].onclick();
assert.equal(draft.window,"binary_sensor.contact_37");
assert.equal($("sensorDialog").open,false);
$("windowSensor").onclick();$("sensorClear").onclick();assert.equal(draft.window,"");
$("batteryPicker").onclick();assert.equal(results().length,2);results()[0].onclick();
assert.equal(draft.batteries.join(),"sensor.used,binary_sensor.low");
assert.equal(edits,3);
console.log("Sensor search, ranking, cancel, select and unlink OK");
