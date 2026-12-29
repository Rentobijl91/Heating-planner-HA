"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"web/app.js"),"utf8");
let clicked,activePointer=null;
function element(tag,text,cls){
 const classes=new Set((cls||"").split(" ").filter(Boolean));
 return {tag,textContent:text??"",children:[],classList:{
  add:x=>classes.add(x),remove:(...xs)=>xs.forEach(x=>classes.delete(x)),
  toggle:(x,yes)=>yes?classes.add(x):classes.delete(x),contains:x=>classes.has(x)
 },style:{},scrollTop:0,disabled:false,
 append(...items){this.children.push(...items);for(const item of items)item.parent=this},
 replaceChildren(){this.children=[]},setAttribute(name,value){this[name]=value},
 focus(){clicked=this},setPointerCapture(p){activePointer=p},hasPointerCapture(p){return activePointer===p},
 releasePointerCapture(){activePointer=null},
 getBoundingClientRect(){const i=this.parent?.children.indexOf(this)??0;return this.tag==="list"?{top:0,bottom:400}:{top:i*60,bottom:(i+1)*60}}};
}
const dom={orderList:element("list")};
const state={zones:[{entity:"a",name:"Badkamer"},{entity:"b",name:"Garage"},{entity:"c",name:"Woonkamer"}]};
const ctx=vm.createContext({state,orderDraft:["a","b","c"],orderSaving:false,node:element,
 $:id=>dom[id],zoneLabel:z=>z.name});
vm.runInContext(source.slice(source.indexOf("function moveOrderItem("),source.indexOf('function setOrderSaving(')),ctx);
const normalize=x=>JSON.parse(JSON.stringify(x));
assert.deepEqual(normalize(ctx.moveOrderItem(["a","b","c"],2,0)),["c","a","b"]);
assert.deepEqual(normalize(ctx.moveOrderItem(["a","b","c"],0,2)),["b","c","a"]);
assert.deepEqual(normalize(ctx.moveOrderItem(["a","b","c"],0,-1)),["a","b","c"]);
assert.deepEqual(normalize(ctx.orderedZones(state.zones,["c","a"])).map(z=>z.entity),["c","a","b"]);
ctx.renderOrderList();
let rows=dom.orderList.children;
assert.equal(rows[0].children[2].disabled,true);
assert.equal(rows[2].children[3].disabled,true);
rows[2].children[2].onclick();
assert.deepEqual(normalize(ctx.orderDraft),["a","c","b"]);
assert.equal(clicked["aria-label"],"Woonkamer naar boven");
rows=dom.orderList.children;
rows[1].children[2].onclick();
assert.deepEqual(normalize(ctx.orderDraft),["c","a","b"]);
rows=dom.orderList.children;
const handle=rows[0].children[0];
const event={pointerId:1,button:0,clientY:20,preventDefault(){}};
handle.onpointerdown(event);
handle.onpointermove({...event,clientY:155});
assert.equal(rows[2].classList.contains("drop-after"),true);
handle.onpointerup({...event,clientY:155});
assert.deepEqual(normalize(ctx.orderDraft),["a","b","c"]);
rows=dom.orderList.children;
const cancelHandle=rows[0].children[0];
cancelHandle.onpointerdown(event);cancelHandle.onpointermove({...event,clientY:155});
cancelHandle.onpointercancel(event);
assert.deepEqual(normalize(ctx.orderDraft),["a","b","c"]);
console.log("Alle tests voor zonevolgorde, pijltjes en slepen geslaagd.");
