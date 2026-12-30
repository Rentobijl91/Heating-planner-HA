"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"web/app.js"),"utf8");
const ctx=vm.createContext({});
const run=(start,end)=>vm.runInContext(source.slice(source.indexOf(start),source.indexOf(end)),ctx);
run("function parseTemperature(","function setupTemperatureInput(");
run("function validTimeBlock(","function renderWeek(");
const gaps=blocks=>JSON.parse(JSON.stringify(ctx.baseRanges(blocks)));
assert.deepEqual(gaps([]),[[0,1440]]);
assert.deepEqual(gaps([{start:360,end:480},{start:1080,end:1200}]),[[0,360],[480,1080],[1200,1440]]);
assert.deepEqual(gaps([{start:0,end:1440}]),[]);
assert.deepEqual(gaps([{start:600,end:900},{start:300,end:650},{start:900,end:1000}]),[[0,300],[1000,1440]]);
assert.deepEqual(gaps([{start:null,end:300},{start:20,end:10},{start:0,end:1441}]),[[0,1440]]);
const plain=x=>JSON.parse(JSON.stringify(x));
assert.deepEqual(plain(ctx.newRangeForGap([360,600],422)),{start:420,end:480});
assert.deepEqual(plain(ctx.newRangeForGap([360,600],595)),{start:540,end:600});
assert.deepEqual(plain(ctx.newRangeForGap([480,510],495)),{start:480,end:510});
assert.deepEqual(plain(ctx.defaultNewRange([])),{start:360,end:420});
assert.deepEqual(plain(ctx.defaultNewRange([{start:0,end:480},{start:510,end:1440}])),{start:480,end:510});
assert.equal(ctx.defaultNewRange([{start:0,end:1440}]),null);
const orig={start:360,end:480},bounds={lo:300,hi:600};
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"move",59)),{start:420,end:540});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"move",400)),{start:480,end:600});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"move",-100)),{start:300,end:420});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"start",-100)),{start:300,end:480});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"start",200)),{start:465,end:480});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"end",200)),{start:360,end:600});
assert.deepEqual(plain(ctx.draggedRange(orig,bounds,"end",-200)),{start:360,end:375});
assert.deepEqual(plain(ctx.draggedRange({start:362,end:370},{lo:0,hi:1440},"end",-30)),{start:362,end:370});
assert.deepEqual(plain(ctx.dragBounds([{start:100,end:300},orig,{start:600,end:900}],orig)),bounds);
assert.equal(ctx.dragBounds([orig,{start:400,end:600}],orig),null);
assert.equal(ctx.validateBlockEdit({start:120,end:180,temp:22.5},[],{min:5,max:30,step:1}),"");
assert.equal(ctx.validateBlockEdit({start:1380,end:1440,temp:22.5},[],{min:5,max:30,step:.5}),"");
assert.match(ctx.validateBlockEdit({start:120,end:180,temp:22.5},[{start:130,end:140}],{}),/overlapt/);
assert.match(ctx.validateBlockEdit({start:120,end:120,temp:22.5},[],{}),/eindtijd/);
assert.match(ctx.validateBlockEdit({start:120,end:180,temp:31},[],{}),/tussen/);
assert.match(ctx.validateBlockEdit({start:120,end:180,temp:22.25},[],{min:5,max:30,step:.5}),/halve graden/);
assert.equal(ctx.parseTemperature("17,5"),17.5);
assert.equal(ctx.parseTemperature("17.5"),17.5);
assert.equal(ctx.parseTemperature("17"),17);
assert.equal(ctx.parseTemperature("17,"),null);
assert.equal(ctx.parseTemperature(""),null);
assert.equal(ctx.parseTemperature("17x"),null);
assert.equal(ctx.temperatureText(17.5),"17,5");
assert.equal(ctx.halfDegreeStep(17,+1,5,30),17.5);
assert.equal(ctx.halfDegreeStep(17.5,-1,5,30),17);
assert.equal(ctx.halfDegreeStep(17.2,+1,5,30),17.5);
assert.equal(ctx.halfDegreeStep(17.2,-1,5,30),17);
assert.equal(ctx.halfDegreeStep(30,+1,5,30),30);
assert.equal(ctx.halfDegreeStep(5,-1,5,30),5);
assert.equal(ctx.halfDegreeStep(5.2,-1,5.2,25),5.5);
console.log("Alle kalender-, sleep-, overlap- en temperatuurtests geslaagd.");

// Exercise rendered week labels and the actual touch controls using a small DOM double.
function element(tag,text,cls){
 return {tag,textContent:text??"",className:cls??"",children:[],style:{},dataset:{},
  append(...items){this.children.push(...items)},
  replaceChildren(...items){this.children=items},
  replaceWith(replacement){this.replacedBy=replacement},
  setAttribute(name,value){this[name]=value},
  getBoundingClientRect(){return {left:0,width:720,top:0,height:44}},
  setPointerCapture(){},
  querySelector(selector){return this.children.find(e=>e.className===selector.slice(1))||null},
  classList:{add(){}},
  showModal(){this.open=true},
  close(){this.open=false}};
}
const dom={baseSummary:element("span"),dayCount:element("span"),dayPanel:{open:false,scrollIntoView(){}},week:element("div"),baseLegend:element("span")};
const days=["Maandag","Dinsdag","Woensdag","Donderdag","Vrijdag","Zaterdag","Zondag"];
const home={base:17.5,days:[[{start:360,end:480},{start:1080,end:1200}],...Array.from({length:6},()=>[])]};
home.days[0].forEach(b=>b.temp=22.5);
const away={base:15.5,days:Array.from({length:7},()=>[])};
Object.assign(ctx,{node:element,$:id=>dom[id],draft:{},state:{},days,selectedDay:0,selectedProfile:"home",profileNames:{home:"Thuis",away:"Afwezig"},activeDrag:null,
 profile:()=>home,displayTemp:value=>Number.isFinite(value)?value.toLocaleString("nl-NL")+"°":"—",
 timeText:m=>String(m),chooseDay:()=>{}});
run("function setupTemperatureInput(","function displayTemp(");
run("function renderWeek(","function renderDay(");
ctx.renderWeek();
assert.equal(dom.baseLegend.textContent,"Basis 17,5°");
const track=dom.week.children[0].children[1];
const gray=track.children.filter(e=>e.className==="base-segment");
assert.equal(gray.length,3);
assert.deepEqual(gray.map(e=>e.children[0].textContent),["17,5°","17,5°","17,5°"]);
assert.deepEqual(gray.map(e=>e.style.left),["0%",(480/1440*100)+"%",(1200/1440*100)+"%"]);
assert.equal(track.children.filter(e=>e.className==="segment").length,2);
assert.equal(dom.week.children[1].children[1].children.filter(e=>e.className==="base-segment")[0].style.width,"100%");
ctx.selectedProfile="away";ctx.profile=()=>away;ctx.renderWeek();
assert.equal(dom.baseLegend.textContent,"Basis 15,5°");
assert.equal(dom.week.children[0].children[1].children.filter(e=>e.className==="base-segment")[0].children[0].textContent,"15,5°");

const input=element("input");
input.dataset={min:"5",max:"25",fallback:"19"};
input.value="17,5";let changed;
ctx.setupTemperatureInput(input,"Basistemperatuur",v=>changed=v);
input.replacedBy.children[2].onclick();assert.equal(input.value,"18");assert.equal(changed,18);
input.replacedBy.children[0].onclick();assert.equal(input.value,"17,5");assert.equal(changed,17.5);
input.value="16,5";input.oninput();assert.equal(changed,16.5);
input.value="16.5";input.oninput();assert.equal(changed,16.5);
console.log("Weeklabels en temperatuurknoppen geslaagd.");

// The actual editor handlers with a deterministic DOM double, including
// touch-style pointer interaction, draft-only edits and cancellation.
const editIds=["dayTitle","dayTabs","dayTimeline","blocks","blockStart","blockEnd","blockTemperature",
 "blockDialogTitle","blockDialogContext","blockDelete","blockApply","blockError","blockPreviewSegment",
 "blockPreviewDuration","blockDialog"];
for(const id of editIds)dom[id]=element("div");
dom.blockDialog.open=false;
let marks=0;
Object.assign(ctx,{draft:{entity:"climate.badkamer",name:"Badkamer"},selectedProfile:"home",selectedDay:0,
 profile:()=>home,blockEdit:null,ignoreTimelineClickUntil:0,activeDrag:null,busy:false,
 entityFor:()=>({min:5,max:30,step:.5}),zoneLabel:z=>z.name,profileNames:{home:"Thuis"},
 bounds:()=>{},formatDuration:m=>m+" min",mark:()=>{marks++},notify:()=>{}});
run("function timeText(","function syncSaveButtons(");
run("function chooseDay(","function validTimeBlock(");
run("function renderDay(","function render(){");
ctx.renderWeek();ctx.renderDay();
const firstBlock=home.days[0][0];
const firstTrack=()=>dom.week.children[0].children[1];
const firstSegment=()=>firstTrack().children.find(e=>e.className==="segment");
firstSegment().onclick();
assert.equal(dom.blockDialog.open,true);
assert.equal(dom.blockStart.value,"06:00");
assert.equal(dom.blockEnd.value,"08:00");
assert.equal(dom.blockTemperature.value,"22,5");
dom.blockStart.value="23:00";dom.blockEnd.value="22:00";ctx.saveBlockEdit();
assert.equal(dom.blockDialog.open,true);
assert.match(dom.blockError.textContent,/eindtijd/);
assert.equal(firstBlock.start,360);
dom.blockStart.value="06:00";dom.blockEnd.value="08:15";dom.blockTemperature.value="23";
ctx.saveBlockEdit();
assert.equal(dom.blockDialog.open,false);
assert.deepEqual(firstBlock,{start:360,end:495,temp:23});
assert.equal(marks,1);
ctx.blockEdit=null;
const segment=firstSegment();
function pointer(target,x,y=20,id=1){return {button:0,isPrimary:true,pointerType:"touch",target,clientX:x,clientY:y,pointerId:id,cancelable:true,preventDefault(){}}}
segment.onpointerdown(pointer(segment,200));
segment.onpointermove(pointer(segment,230));
assert.equal(firstBlock.start,360,"drag previews must not mutate draft yet");
segment.onpointerup(pointer(segment,230));
assert.deepEqual(firstBlock,{start:420,end:555,temp:23});
assert.equal(marks,2);
ctx.ignoreTimelineClickUntil=0;
const resized=firstSegment(),endGrip=resized.children[2];
resized.onpointerdown(pointer(endGrip,280));
resized.onpointermove(pointer(endGrip,295));
resized.onpointerup(pointer(endGrip,295));
assert.equal(firstBlock.end,585);
assert.equal(marks,3);
ctx.ignoreTimelineClickUntil=0;
const cancelled=firstSegment();
cancelled.onpointerdown(pointer(cancelled,200));
cancelled.onpointermove(pointer(cancelled,250));
cancelled.onpointercancel(pointer(cancelled,250));
assert.equal(firstBlock.start,420);
assert.equal(marks,3);
ctx.ignoreTimelineClickUntil=0;
const gap=firstTrack().children.filter(e=>e.className==="base-segment")[1];
gap.onclick({detail:1,clientX:390});
assert.equal(dom.blockDialog.open,true);
assert.equal(dom.blockStart.value,"13:00");
assert.equal(dom.blockEnd.value,"14:00");
assert.equal(home.days[0].length,2,"new block should remain a dialog draft");
dom.blockStart.value="07:30";
ctx.saveBlockEdit();
assert.match(dom.blockError.textContent,/overlapt/);
assert.equal(home.days[0].length,2);
dom.blockStart.value="13:00";ctx.saveBlockEdit();
assert.equal(home.days[0].length,3);
assert.equal(marks,4);
assert.equal(away.days[0].length,0,"edits do not affect other programs");
console.log("Tijdvakdialoog, tikken, slepen, uitrekken, annuleren en overlapbeveiliging geslaagd met DOM-test.");

assert.equal(dom.dayCount.textContent,"3 tijdvakken");
assert.equal(dom.dayPanel.open,false);
dom.week.children[1].children[0].onclick();
assert.equal(dom.dayPanel.open,true);
assert.equal(dom.dayTitle.textContent,"Dinsdag");
assert.equal(dom.dayCount.textContent,"0 tijdvakken");
dom.dayPanel.open=false;
ctx.renderDay();ctx.renderWeek();
assert.equal(dom.dayPanel.open,false);
assert.equal(dom.baseSummary.textContent,"Thuis · 17,5°");
const folds=["overrideSection","weekPanel","dayPanel","basePanel"];
const savedPanels=new Map([["heating-planner.panel.dayPanel","open"]]);
ctx.localStorage={getItem:k=>savedPanels.get(k)??null,setItem:(k,v)=>savedPanels.set(k,v)};
for(const id of folds)dom[id]={open:id==="weekPanel",addEventListener(type,fn){this[type]=fn}};
run('for(const id of ["overrideSection",','$("newBlock").onclick=');
assert.equal(dom.dayPanel.open,true);
assert.equal(dom.weekPanel.open,true);
assert.equal(dom.basePanel.open,false);
dom.weekPanel.open=false;dom.weekPanel.toggle();
assert.equal(savedPanels.get("heating-planner.panel.weekPanel"),"closed");
ctx.localStorage={getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}};
run('for(const id of ["overrideSection",','$("newBlock").onclick=');
dom.dayPanel.toggle();
console.log("Inklappen, laatst gekozen stand en geblokkeerde browseropslag geslaagd.");
