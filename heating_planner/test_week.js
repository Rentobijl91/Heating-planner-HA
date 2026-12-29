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
console.log("Alle kalender- en temperatuurtests geslaagd.");

// Exercise rendered week labels and the actual touch controls using a small DOM double.
function element(tag,text,cls){
 return {tag,textContent:text??"",className:cls??"",children:[],style:{},dataset:{},
  append(...items){this.children.push(...items)},
  replaceChildren(...items){this.children=items},
  replaceWith(replacement){this.replacedBy=replacement},
  setAttribute(name,value){this[name]=value}};
}
const dom={week:element("div"),baseLegend:element("span")};
const days=["Maandag","Dinsdag","Woensdag","Donderdag","Vrijdag","Zaterdag","Zondag"];
const home={base:17.5,days:[[{start:360,end:480},{start:1080,end:1200}],...Array.from({length:6},()=>[])]};
home.days[0].forEach(b=>b.temp=22.5);
const away={base:15.5,days:Array.from({length:7},()=>[])};
Object.assign(ctx,{node:element,$:id=>dom[id],draft:{},state:{},days,selectedDay:0,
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
ctx.profile=()=>away;ctx.renderWeek();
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
