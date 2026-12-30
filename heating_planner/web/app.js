"use strict";
const $=id=>document.getElementById(id);
const days=["Maandag","Dinsdag","Woensdag","Donderdag","Vrijdag","Zaterdag","Zondag"];
const clone=x=>JSON.parse(JSON.stringify(x));
const profileNames={home:"Thuis",away:"Afwezig",vacation:"Vakantie"};
let orderDraft=[],orderSaving=false,resumeCheckingUntil=0,activeDrag=null,ignoreTimelineClickUntil=0,blockEdit=null;
let state={zones:[],entities:[],helpers:[]}, draft=null, selectedDay=0, selectedProfile="home", dirty=false, busy=false, loading=true, inFlight=false, modeDirty=false;
const prefix=document.querySelector('meta[name=ingress-prefix]').content||location.pathname.match(/^\/api\/hassio_ingress\/[A-Za-z0-9_-]+/)?.[0]||"";
function profile(){return draft.profiles[selectedProfile]}
const csrf=document.querySelector('meta[name=csrf]').content;
function node(tag,text,cls){const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n}
function notify(text,error=false){if($("saveError")){$("saveError").hidden=!error;$("saveError").textContent=error?text:""}$("banner").textContent=text;$("banner").className=error?"error":"";$("banner").hidden=false}
async function request(path,data){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),25000);
 const options=data===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-Planner-CSRF":csrf},body:JSON.stringify(data)};
 try{
  const r=await fetch(prefix+"/api/"+path,{...options,signal:controller.signal,credentials:"same-origin",cache:"no-store"});
  if(!r.ok){let msg;try{msg=(await r.json()).error}catch{}throw Error(msg||"Verbinding met Home Assistant nog niet gereed ("+r.status+").")}
  return await r.json()
 }finally{clearTimeout(timeout)}
}
function entityFor(id){return state.entities.find(e=>e.entity===id)}
// HA can combine an identical device and entity name, e.g. Garage Garage lokaal.
function cleanFriendlyName(value,entity){
 const fallback=String(entity||"").replace(/^climate\./,"").replace(/_/g," ").trim().replace(/^./,c=>c.toUpperCase());
 let name=String(value||"").trim().replace(/\s+/g," ");
 if(!name||name===entity)name=fallback;
 name=name.replace(/(?:\s*[-–—·]\s*|\s+)(?:lokaal|local)$/i,"").trim();
 const words=name.split(" ");
 for(let size=Math.floor(words.length/2);size>=1;size--){
  if(words.slice(0,size).join(" ").toLowerCase()===words.slice(size,size*2).join(" ").toLowerCase()){
   words.splice(size,size);size=Math.floor(words.length/2)+1;
  }
 }
 return (words.join(" ").trim()||fallback||"Thermostaat").slice(0,80).trim();
}
function automaticName(zone){return cleanFriendlyName(entityFor(zone.entity)?.name||zone.name,zone.entity)}
function inferredNameMode(zone){
 if(zone.name_mode==="auto"||zone.name_mode==="custom")return zone.name_mode;
 const ent=entityFor(zone.entity);
 // Before 0.3.1 there was no distinction between imported and manually entered names.
 if(ent&&(zone.name===ent.name||zone.name===cleanFriendlyName(ent.name,zone.entity)))return "auto";
 if(!ent&&cleanFriendlyName(zone.name,zone.entity)===cleanFriendlyName(zone.entity,zone.entity))return "auto";
 return "custom";
}
function zoneLabel(zone){return inferredNameMode(zone)==="auto"?automaticName(zone):zone.name}
function prepareDraft(zone){const result=clone(zone);result.expected_zone=clone(zone);result.name_mode=inferredNameMode(zone);if(result.name_mode==="auto")result.name=automaticName(zone);return result}
function renderName(syncInput=false){
 if(!draft)return;
 const auto=draft.name_mode==="auto";
 if(auto)draft.name=automaticName(draft);
 $("zoneTitle").textContent=draft.name||"Naamloze zone";
 $("autoName").checked=auto;$("name").disabled=auto;
 if(auto||syncInput)$("name").value=draft.name;
}
function bounds(input,ent){input.dataset.min=ent?.min??5;input.dataset.max=ent?.max??30;input.dataset.fallback=ent?.target??19}
function parseTemperature(value){
 const normalized=String(value).trim().replace(",",".");
 if(!/^-?\d+(?:\.\d+)?$/.test(normalized))return null;
 const n=Number(normalized);return Number.isFinite(n)?n:null;
}
function temperatureText(value){return Number.isFinite(value)?String(value).replace(".",","):""}
function setTemperatureInput(input,value){input.value=temperatureText(value)}
function halfDegreeStep(value,direction,min,max,fallback=19){
 const lo=Math.ceil(min*2-1e-8),hi=Math.floor(max*2+1e-8);
 if(lo>hi)return min;
 const current=Number.isFinite(value)?value:Math.min(max,Math.max(min,fallback));
 const next=direction>0?Math.floor(current*2+1e-8)+1:Math.ceil(current*2-1e-8)-1;
 return Math.max(lo,Math.min(hi,next))/2;
}
function setupTemperatureInput(input,label,onChange){
 input.type="text";input.inputMode="decimal";input.autocomplete="off";
 const wrap=node("div",null,"temp-control");input.replaceWith(wrap);
 const button=direction=>{
  const b=node("button",direction<0?"−":"+","secondary temp-step");b.type="button";
  b.setAttribute("aria-label",label+(direction<0?" verlagen":" verhogen")+" met 0,5 °C");
  b.onclick=()=>{const value=halfDegreeStep(parseTemperature(input.value),direction,Number(input.dataset.min??5),Number(input.dataset.max??30),Number(input.dataset.fallback??19));setTemperatureInput(input,value);onChange(value)};
  return b
 };
 wrap.append(button(-1),input,button(1));
 input.oninput=()=>onChange(parseTemperature(input.value));
}
function displayTemp(t){return Number.isFinite(t)?t.toLocaleString("nl-NL")+"°":"—"}
function timeText(m){return String(Math.floor(m/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0")}
function parseTime(value){if(value==="24:00")return 1440;if(!/^([01]\d|2[0-3]):[0-5]\d$/.test(value))return null;const [h,m]=value.split(":").map(Number);return h*60+m}
function syncSaveButtons(){$("save").textContent=dirty?"Opslaan *":"Opslaan";$("saveSchedule").disabled=!dirty;$("saveSchedule").textContent=dirty?"Opslaan *":"Opslaan"}
function mark(){dirty=true;syncSaveButtons()}
function canLeave(){return !dirty||confirm("Wijzigingen weggooien?")}
function setDraft(zone){draft=prepareDraft(zone);if(!state.zones.some(z=>z.entity===zone.entity))draft.expected_zone=null;selectedDay=0;selectedProfile=state.mode?.active||"home";dirty=false;render()}
function makeDraft(ent){const base=Number.isFinite(ent.target)&&ent.target>=ent.min&&ent.target<=ent.max?ent.target:ent.min;const schedule={base,days:Array.from({length:7},()=>[])};return{entity:ent.entity,name:cleanFriendlyName(ent.name,ent.entity),name_mode:"auto",enabled:false,profiles:Object.fromEntries(Object.keys(profileNames).map(k=>[k,clone(schedule)]))}}
async function refresh(){
 if(inFlight)return;inFlight=true;
 try{
  state=await request("state");
  loading=false;$("loading").hidden=true;$("add").disabled=!!state.error;$("modeSettings").hidden=false;
  $("clock").textContent=state.time?new Date(state.time).toLocaleString("nl-NL",{timeZone:state.timezone,weekday:"long",hour:"2-digit",minute:"2-digit"})+" · "+state.timezone:"Geen verbinding";
  if(state.error)notify(state.error,true);else if(state.demo&&!$("banner").textContent)notify("Demomodus · er worden geen echte apparaten aangestuurd.");
  else if($("banner").dataset.connectionError==="true"){$("banner").hidden=true;$("banner").dataset.connectionError=""}
  renderMode();renderZones();renderActivity();if(draft)refreshReadings();if(!draft&&state.zones.length){setDraft(state.zones[0])}else if(draft){renderStatus();renderProfileTabs();if(!$("blockDialog").open&&!activeDrag&&!$("week").contains(document.activeElement))renderWeek();if(!activeDrag)updateCurrentMarkers()}
 }catch(e){
  if(loading){$("loading").hidden=false;$("loadingText").textContent="Verbinding duurt langer dan verwacht. We proberen het automatisch opnieuw.";$("retry").hidden=false}
  else {notify("Verbinding tijdelijk onderbroken. Opnieuw proberen…",true);$("banner").dataset.connectionError="true"}
 }finally{inFlight=false}
}
function selectOptions(element,options,selected){element.replaceChildren();for(const [v,label] of options){const o=node("option",label);o.value=v;element.append(o)}if(options.some(x=>x[0]===selected))element.value=selected}
function helperOptions(domain,selected){const list=state.helpers.filter(h=>h.entity.startsWith(domain+"."));const items=[["","Niet gekoppeld"],...list.map(h=>[h.entity,h.name+" ("+h.entity+")"])];if(selected&&!items.some(x=>x[0]===selected))items.push([selected,selected+" (niet beschikbaar)"]);return items}
function updateMappings(preferredAway,preferredVac){
 const status=$("statusHelper").value;
 $("statusMapping").hidden=!status;$("manualMode").disabled=!!status;
 const helper=state.helpers.find(h=>h.entity===status),options=helper?.options||[];
 selectOptions($("awayValue"),options.map(x=>[x,x]),preferredAway||options.find(x=>x.toLowerCase()==="afwezig")||options.find(x=>x.toLowerCase()==="away")||"");
 selectOptions($("vacationValue"),[["","Geen aparte status"],...options.map(x=>[x,x])],preferredVac||"");
}
let originalTrip=null;
function renderMode(){
 const m=state.mode;if(!m)return;
 $("activeMode").textContent=profileNames[m.active]||"Thuis";
 $("modeSource").textContent=m.settings.status_entity||m.settings.vacation_entity?"Automatisch / helpers":"Handmatig";
 $("modeWarning").hidden=!m.warning;$("modeWarning").textContent=m.warning||"";
 const trip=m.trip,ts=Date.parse(state.time)/1000;
 const upcoming=trip&&ts<trip.arrival+7200;
 $("tripSummary").hidden=!upcoming;
 $("tripSummary").textContent=upcoming?(ts<trip.departure?"Vertrek "+formatDeadline(new Date(trip.departure*1000)):ts<trip.arrival?"Terugkomst "+formatDeadline(new Date(trip.arrival*1000)):"Thuis tot "+formatDeadline(new Date((trip.arrival+7200)*1000))):"";
 if(upcoming&&ts>=trip.departure)$("modeSource").textContent="Vakantieplanning";
 else if(state.helpers.some(h=>h.entity===m.settings.home_timer&&h.state==="active"))$("modeSource").textContent="Tijdelijk thuis";
 if(modeDirty)return;
 originalTrip=m.settings.trip||null;
 $("dashboardOn").checked=!!m.settings.dashboard;
 selectOptions($("homeTimer"),helperOptions("timer",m.settings.home_timer),m.settings.home_timer);
 renderDashboard();
 const linked=m.settings.return_entity;
 const options=helperOptions("input_datetime",linked);
 options[0][1]="Datum en tijd in de planner";
 selectOptions($("returnHelper"),options,linked||"");
 $("tripOn").checked=!!(linked||upcoming);
 $("tripFields").hidden=!$("tripOn").checked;
 $("tripStart").value=m.settings.trip?.start||"";
 $("tripEnd").value=m.settings.trip?.end||"";
 $("tripHours").value=String(m.settings.return_hours??m.settings.trip?.hours??6);
 showReturnFields();
 $("tripHint").textContent="Lokale tijd · "+(state.timezone||"Home Assistant");
 $("manualMode").value=m.settings.manual;
 $("manualHoldMinutes").value=m.settings.manual_hold_minutes??60;renderManualHoldDuration();
 selectOptions($("statusHelper"),helperOptions("input_select",m.settings.status_entity),m.settings.status_entity);
 selectOptions($("vacationHelper"),helperOptions("input_boolean",m.settings.vacation_entity),m.settings.vacation_entity);
 updateMappings(m.settings.away_value,m.settings.vacation_value);
}
function renderProfileTabs(){
 if(!draft)return;
 $("profileTabs").replaceChildren();
 const active=state.mode?.active||"home";
 for(const [key,name] of Object.entries(profileNames)){
  const b=node("button",null,key===selectedProfile?"active":"");b.type="button";b.setAttribute("role","tab");b.setAttribute("aria-selected",String(key===selectedProfile));b.append(node("span",name));if(key===active)b.append(node("span","Actief","profile-active-label"));
  b.onclick=()=>{selectedProfile=key;renderProfileTabs();setTemperatureInput($("base"),profile().base);renderWeek();renderDay()};
  $("profileTabs").append(b)
 }
 $("profileHint").textContent=selectedProfile===active?"Actief programma":"Je bewerkt "+profileNames[selectedProfile];
}
function batteryLabel(items){
 if(!items?.length)return "";
 const levels=items.map(x=>x.level).filter(Number.isFinite);
 const lowest=levels.length?Math.min(...levels):null;
 const unknown=items.some(x=>x.low==null);
 let label=items.some(x=>x.low&&x.level==null)?"Laag":lowest!==null?lowest.toLocaleString("nl-NL")+" %":unknown?"Onbekend":"OK";
 if(unknown&&label!=="Onbekend")label+=" · ?";
 return label;
}
function windowLabel(w){
 if(!w)return "";
 if(w.reading==="unknown")return "Raamsensor onbekend";
 if(w.paused)return w.reading==="off"?"Raam dicht · wachttijd":"Raam open · pauze";
 return w.reading==="on"?"Raam open":"";
}
function sensorSummary(){
 const n=draft.batteries?.length||0;
 $("linkedCount").textContent=[draft.window?"Raam":"",n?n+(n===1?" batterij":" batterijen"):""].filter(Boolean).join(" · ")||"Niet gekoppeld";
}
function refreshReadings(){
 const readings=state.batteries?.[draft.entity]||[];
 for(const label of $("linkedBatteries").querySelectorAll("[data-sensor]")){
  const item=readings.find(x=>x.entity===label.dataset.sensor);
  label.textContent=item?batteryLabel([item]):"—";
 }
}
function sensorText(value){
 return String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
}
function sensorTitle(s){
 return (s.name && s.name!==s.entity?s.name:s.entity.split(".").pop()).replace(/_/g," ");
}
function sensorChoices(sensors,zone,room,windows,query,showAll){
 const words=sensorText(query).split(" ").filter(Boolean);
 const tokens=sensorText(room).split(" ").filter(Boolean);
 const distinctive=tokens.filter(t=>!["slaapkamer","kamer","lokaal","thermostaat"].includes(t));
 const keys=distinctive.length?distinctive:tokens;
 const rows=[];
 for(const s of sensors){
  if(windows!==(s.kind==="window")||(!windows&&zone.batteries?.includes(s.entity)))continue;
  const text=sensorText(sensorTitle(s)+" "+s.entity);
  if(!words.every(w=>text.includes(w)))continue;
  const contact=(["window","door","garage_door","opening"].includes(s.device_class)||/raam|deur|contact|window|door|venster/.test(text))
    && !/beweging|motion|keyboard|toetsenbord|apple tv|rookmelder|deurbel/.test(text);
  const selected=windows&&zone.window===s.entity;
  if(windows&&!showAll&&!words.length&&!contact&&!selected)continue;
  const roomMatch=keys.length&&keys.every(k=>text.split(" ").includes(k));
  const relevant=windows?contact:/tado|thermosta|radiator|trv/.test(text);
  const score=(selected?8:0)+(roomMatch?4:0)+(relevant?2:0);
  rows.push({s,score});
 }
 return rows.sort((a,b)=>b.score-a.score||sensorTitle(a.s).localeCompare(sensorTitle(b.s),"nl",{numeric:true})).map(row=>row.s);
}
function openSensorPicker(windows){
 const dialog=$("sensorDialog"),search=$("sensorSearch"),all=$("sensorAll"),list=$("sensorResults");
 const zone=draft,room=zoneLabel(zone);
 $("sensorTitle").textContent=(windows?"Raamcontact":"Batterijsensor")+" · "+room;
 search.value="";all.checked=false;
 $("sensorClear").hidden=!windows;
 function choose(id){
  dialog.close();
  if(draft!==zone)return;
  if(windows){
   if((zone.window||"")===id)return;
   zone.window=id;
  }else zone.batteries=[...new Set([...(zone.batteries||[]),id])];
  mark();renderLinks();
 }
 function draw(){
  $("sensorAllLabel").hidden=!windows||!!sensorText(search.value);
  const matches=sensorChoices(state.sensors||[],zone,room,windows,search.value,all.checked);
  list.replaceChildren();list.scrollTop=0;
  $("sensorCount").textContent=matches.length?matches.length+(matches.length===1?" resultaat":" resultaten"):
    windows&&!all.checked&&!sensorText(search.value)?"Geen contacten herkend. Kies ‘Alle sensoren tonen’.":"Geen resultaten. Probeer een andere zoekterm.";
  for(const s of matches){
   const button=node("button",null,"sensor-choice"),name=sensorTitle(s);
   button.type="button";
   button.append(node("strong",name),node("small",s.entity,"muted"));
   if(windows&&zone.window===s.entity){
    button.setAttribute("aria-current","true");button.firstChild.textContent="✓ "+name;
   }
   button.onclick=()=>choose(s.entity);list.append(button);
  }
 }
 $("sensorClose").onclick=()=>dialog.close();
 $("sensorClear").onclick=()=>choose("");
 search.oninput=all.onchange=draw;
 draw();dialog.showModal();search.focus();
}
$("windowSensor").onclick=()=>openSensorPicker(true);
$("batteryPicker").onclick=()=>openSensorPicker(false);
function renderLinks(){
 const sensors=state.sensors||[],list=$("linkedBatteries");
 list.replaceChildren();sensorSummary();
 const current=sensors.find(s=>s.entity===draft.window);
 $("windowSensor").textContent=current?sensorTitle(current):draft.window?draft.window+" (onbekend)":"Geen raamdetectie";
 const ids=draft.batteries||[];
 const available=sensors.some(s=>s.kind!=="window"&&!ids.includes(s.entity));
 $("batteryPicker").textContent=ids.length>=20?"Maximaal 20 batterijen":available?"Batterijsensor zoeken":"Geen andere batterijsensoren gevonden";
 $("batteryPicker").disabled=!available||ids.length>=20;
 const readings=state.batteries?.[draft.entity]||[];
 for(const id of ids){
  const item=readings.find(x=>x.entity===id),name=sensors.find(x=>x.entity===id)?.name||id;
  const row=node("div",null,"sensor-row"),info=node("div"),del=node("button","×","secondary");
  const level=node("span",item?batteryLabel([item]):"—");level.dataset.sensor=id;
  info.append(node("strong",name+" · "),level,node("small",id,"muted"));
  del.type="button";del.setAttribute("aria-label",name+" ontkoppelen");
  del.onclick=()=>{draft.batteries=ids.filter(x=>x!==id);mark();renderLinks()};
  row.append(info,del);list.append(row);
 }
}
function renderActivity(){
 const filter=$("logZone"),list=$("activityList"),events=state.events||[],value=filter.value;
 const names=new Map(state.zones.map(z=>[z.entity,zoneLabel(z)]));
 for(const event of events)if(event.entity&&!names.has(event.entity))names.set(event.entity,event.name);
 const choices=[["","Alle ruimtes"],...names];
 if(filter.dataset.options!==JSON.stringify(choices)){
  selectOptions(filter,choices,value);filter.dataset.options=JSON.stringify(choices);
 }
 const rows=events.filter(e=>!filter.value||!e.entity||e.entity===filter.value);
 $("eventCount").textContent=rows.length+" / 200";
 const scroll=list.scrollTop;list.replaceChildren();
 if(!rows.length)list.append(node("p","Nog geen activiteiten.","muted"));
 for(const e of rows){
  const row=node("div",null,"event-row"),body=node("div");
  const date=new Date(e.time*1000).toLocaleString("nl-NL",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",timeZone:state.timezone||undefined});
  body.append(node("strong",names.get(e.entity)||e.name),node("div",e.message.replace(/(\d)\.(\d+)(?= °C)/,"$1,$2")));
  row.append(node("time",date,"muted"),body);list.append(row);
 }
 list.scrollTop=scroll;
}
$("logZone").onchange=()=>{$("activityList").scrollTop=0;renderActivity()};
function renderZones(){
 $("zones").replaceChildren();$("empty").hidden=!!draft||state.zones.length>0;$("reorder").disabled=state.zones.length<2;
 for(const z of state.zones){
  const ent=entityFor(z.entity),b=node("button",null,"zone"+(draft?.entity===z.entity?" selected":""));
  const items=state.batteries?.[z.entity]||[],windowState=state.windows?.[z.entity]?.warned?"Raampauze · controleer thermostaat":windowLabel(state.windows?.[z.entity]);
  const top=node("span",null,"zone-head");top.append(node("strong",zoneLabel(draft?.entity===z.entity?draft:z)));
  if(items.length){
   const battery=node("span",batteryLabel(items),"battery"+(items.some(x=>x.low)?" low":""));
   battery.title=items.map(x=>x.name+" · "+batteryLabel([x])).join("\n");
   battery.setAttribute("aria-label","Batterij "+battery.textContent);top.append(battery);
  }
  b.type="button";b.append(top,node("span",displayTemp(ent?.current),"temp"),
    node("span",(windowState||(!z.enabled?"Gepauzeerd":!ent?"Niet beschikbaar":"Schema actief"))+" · setpoint "+displayTemp(ent?.target),"muted"));
  b.onclick=()=>{if(canLeave())setDraft(z)};$("zones").append(b);
 }
}
function moveOrderItem(order,from,to){
 if(!Number.isInteger(from)||!Number.isInteger(to)||from<0||to<0||from>=order.length||to>=order.length||from===to)return [...order];
 const next=[...order];next.splice(to,0,next.splice(from,1)[0]);return next;
}
function orderedZones(zones,order){
 const byId=new Map(zones.map(z=>[z.entity,z]));
 const result=[];
 for(const id of order){if(byId.has(id)){result.push(byId.get(id));byId.delete(id)}}
 return result.concat([...byId.values()]);
}
function orderTargetIndex(rows,y){
 const i=rows.findIndex(row=>y<row.getBoundingClientRect().bottom);
 return i<0?rows.length-1:i;
}
function renderOrderList(focusIndex=-1,focusDirection=0){
 const list=$("orderList");list.replaceChildren();
 for(const [i,id] of orderDraft.entries()){
  const z=state.zones.find(z=>z.entity===id),name=z?zoneLabel(z):id;
  const row=node("div",null,"order-row");row.setAttribute("role","listitem");
  const handle=node("span","⠿","order-handle");handle.title="Sleep om te verplaatsen";handle.setAttribute("aria-hidden","true");
  let pointer=null,target=i;
  function paintTarget(event){
   const rows=[...list.children],rect=list.getBoundingClientRect();
   if(event.clientY<rect.top+24)list.scrollTop-=12;
   else if(event.clientY>rect.bottom-24)list.scrollTop+=12;
   target=orderTargetIndex(rows,event.clientY);
   rows.forEach((r,j)=>{r.classList.toggle("drop-before",j===target&&target<i);r.classList.toggle("drop-after",j===target&&target>i)});
  }
  handle.onpointerdown=event=>{
   if(orderSaving||pointer!==null||event.button!==0)return;
   event.preventDefault();pointer=event.pointerId;target=i;handle.setPointerCapture(pointer);row.classList.add("dragging");
  };
  handle.onpointermove=event=>{if(pointer===event.pointerId)paintTarget(event)};
  function finishDrag(event,commit){
   if(pointer!==event.pointerId)return;
   if(commit)paintTarget(event);
   pointer=null;row.classList.remove("dragging");
   for(const r of list.children)r.classList.remove("drop-before","drop-after");
   if(handle.hasPointerCapture(event.pointerId))handle.releasePointerCapture(event.pointerId);
   if(commit&&target!==i&&!orderSaving){orderDraft=moveOrderItem(orderDraft,i,target);renderOrderList()}
  }
  handle.onpointerup=event=>finishDrag(event,true);
  handle.onpointercancel=event=>finishDrag(event,false);
  handle.onlostpointercapture=event=>finishDrag(event,false);
  const title=node("span",name,"order-name");
  function arrow(direction){
   const b=node("button",direction<0?"↑":"↓","secondary order-arrow");b.type="button";
   b.disabled=orderSaving||(direction<0?i===0:i===orderDraft.length-1);
   b.setAttribute("aria-label",name+(direction<0?" naar boven":" naar beneden"));
   b.onclick=()=>{if(orderSaving)return;orderDraft=moveOrderItem(orderDraft,i,i+direction);renderOrderList(i+direction,direction)};
   return b
  }
  const up=arrow(-1),down=arrow(1);row.append(handle,title,up,down);list.append(row);
  if(i===focusIndex){const preferred=focusDirection<0?up:down;const other=focusDirection<0?down:up;(preferred.disabled?other:preferred).focus()}
 }
}
function setOrderSaving(saving){
 orderSaving=saving;$("orderSave").disabled=saving;$("orderCancel").disabled=saving;
 $("orderSave").textContent=saving?"Opslaan…":"Volgorde opslaan";
}
$("reorder").onclick=()=>{
 if(state.zones.length<2)return;
 orderDraft=state.zones.map(z=>z.entity);$("orderError").hidden=true;setOrderSaving(false);renderOrderList();$("orderDialog").showModal()
};
$("orderCancel").onclick=()=>{if(!orderSaving)$("orderDialog").close()};
$("orderDialog").addEventListener("cancel",event=>{if(orderSaving)event.preventDefault()});
$("orderSave").onclick=async()=>{
 if(orderSaving)return;
 $("orderError").hidden=true;setOrderSaving(true);
 try{
  await request("order",{order:orderDraft});
  state.zones=orderedZones(state.zones,orderDraft);renderZones();$("orderDialog").close();notify("Zonevolgorde opgeslagen.");
 }catch(e){$("orderError").textContent=e.message;$("orderError").hidden=false}
 finally{setOrderSaving(false)}
};
function formatClock(date){return date.toLocaleTimeString("nl-NL",{hour:"2-digit",minute:"2-digit",hourCycle:"h23",...(state.timezone?{timeZone:state.timezone}:{})})}
function formatDeadline(date,reference=new Date(state.time||Date.now())){
 const options=state.timezone?{timeZone:state.timezone}:{};
 function dateNumber(d){
  const parts=new Intl.DateTimeFormat("en-GB",{...options,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(d);
  const get=type=>Number(parts.find(p=>p.type===type)?.value);
  return Date.UTC(get("year"),get("month")-1,get("day"))/86400000;
 }
 const diff=dateNumber(date)-dateNumber(reference),clock=formatClock(date);
 if(diff===0)return "vandaag om "+clock;
 if(diff===1)return "morgen om "+clock;
 return date.toLocaleDateString("nl-NL",{...options,weekday:"long",day:"numeric",month:"long"})+" om "+clock;
}
function formatDuration(m){const h=Math.floor(m/60),r=m%60;return [h?h+" uur":"",r?r+" min":""].filter(Boolean).join(" ")}
function renderManualHoldDuration(){const m=Number($("manualHoldMinutes").value);$("manualHoldText").textContent=formatDuration(m);$("manualHoldMinutes").setAttribute("aria-valuetext",formatDuration(m))}
function renderDuration(){const m=Number($("duration").value);$("durationText").textContent=formatDuration(m);$("durationEnd").textContent="Na bevestigen: schema hervat "+formatDeadline(new Date(Date.now()+m*60000));$("duration").setAttribute("aria-valuetext",formatDuration(m));for(const b of $("quickDurations").querySelectorAll("button")){const selected=Number(b.dataset.minutes)===m;b.classList.toggle("active",selected);b.setAttribute("aria-pressed",String(selected))}}
function scheduleMismatch(plan){return Number.isFinite(plan?.actual)&&Number.isFinite(plan?.scheduled)&&Math.abs(plan.actual-plan.scheduled)>1e-5}
function canResume(plan){return !!(plan?.available&&plan.resume_state!=="pending"&&(plan.resume_state==="failed"||plan.override_until||plan.deviating||scheduleMismatch(plan)))}
function overrideInputValue(plan,actual,base){
 return plan?.override_until&&!plan.deviating&&Number.isFinite(plan.expected)?plan.expected:actual??base;
}
function overrideExplanation(plan){
 if(!plan)return "Stel tijdelijk een andere temperatuur in.";
 if(!plan.available)return "Thermostaat uit of niet beschikbaar. De planner wijzigt de HVAC-modus niet.";
 if(plan.resume_state==="pending")return "Hervatten aangevraagd: "+displayTemp(plan.resume_target)+". De planner wacht op bevestiging van Home Assistant.";
 if(plan.resume_state==="failed")return "Hervatten niet bevestigd. Home Assistant meldt nog "+displayTemp(plan.actual)+" in plaats van "+displayTemp(plan.resume_target)+". Probeer opnieuw of controleer de thermostaat.";
 if(plan.override_until){
  const end=formatDeadline(new Date(plan.override_until*1000));
  if(plan.temporary_state==="pending")return "Tijdelijk "+displayTemp(plan.expected)+" aangevraagd tot "+end+". De planner wacht op bevestiging van Home Assistant.";
  if(plan.temporary_state==="failed")return "Tijdelijke instelling niet bevestigd. Home Assistant meldt "+displayTemp(plan.actual)+" in plaats van "+displayTemp(plan.expected)+". Probeer opnieuw of controleer de thermostaat.";
  return plan.deviating?"De temperatuur wijkt af. De tijdelijke instelling loopt tot "+end+".":"Tijdelijk "+displayTemp(plan.expected)+" tot "+end+". Daarna geldt het weekprogramma weer.";
 }
 if(plan.deviating){
  if(plan.next_boundary)return "Afwijking gedetecteerd. Het schema hervat "+formatDeadline(new Date(plan.next_boundary))+", bij het volgende tijdvak.";
  if(plan.manual_until){
   const end=new Date(plan.manual_until*1000);
   if(end.getTime()<=new Date(state.time||Date.now()).getTime())return "De standaardduur is verlopen. Het schema wordt hervat.";
   return "Afwijking gedetecteerd. Het schema hervat "+formatDeadline(end)+" (standaardduur).";
  }
  return "Afwijking gedetecteerd. De planner start binnen ongeveer 15 seconden de standaardduur van "+formatDuration(state.mode?.settings?.manual_hold_minutes??60)+".";
 }
 if(scheduleMismatch(plan))return "Home Assistant meldt nog "+displayTemp(plan.actual)+" in plaats van "+displayTemp(plan.scheduled)+". Kies Schema hervatten om de geplande temperatuur direct opnieuw te sturen.";
 if(plan.returning)return "Voorverwarmen voor thuiskomst "+formatDeadline(new Date(plan.next_boundary))+" · "+displayTemp(plan.scheduled)+".";
 if(plan.preheating)return "Slim voorverwarmen voor het tijdvak van "+formatDeadline(new Date(plan.next_boundary))+" · "+displayTemp(plan.scheduled)+".";
 if(plan.next_boundary)return "Volgend tijdvak: "+formatDeadline(new Date(plan.next_boundary))+".";
 return "Geen tijdvakken ingesteld. De basistemperatuur geldt de hele week.";
}
function compactTimer(plan){
 if(!plan?.available)return "Niet beschikbaar";
 const end=plan.override_until||plan.manual_until;
 if(!end)return displayTemp(plan.actual);
 return displayTemp(plan.override_until?plan.expected:plan.actual)+" tot "+formatDeadline(new Date(end*1000));
}
function renderStatus(){if(!draft)return;renderHeatRate();renderName();const e=entityFor(draft.entity);$("zoneInfo").title=draft.entity;$("zoneInfo").textContent=e?displayTemp(e.current)+" gemeten"+(state.status?.[draft.entity]?" · "+state.status[draft.entity]:""):"Thermostaat niet beschikbaar";
 const plan=state.plans?.[draft.entity],saved=state.zones.find(z=>z.entity===draft.entity);
 $("overrideSection").hidden=!saved?.enabled;$("scheduleTarget").textContent=displayTemp(plan?.scheduled);$("scheduleTarget").previousElementSibling.textContent="Volgens schema · "+(profileNames[plan?.profile]||profileNames[state.mode?.active]||"Thuis");$("actualTarget").textContent=displayTemp(e?.target);
 const paused=state.windows?.[draft.entity]?.paused;
 $("timerSummary").textContent=paused?windowLabel(state.windows[draft.entity]):compactTimer(plan);
 const chip=$("overrideBadge"),resumeState=plan?.resume_state,tempState=plan?.temporary_state;
 const unconfirmed=tempState==="failed"||resumeState==="failed"||(!plan?.override_until&&scheduleMismatch(plan)&&!plan?.deviating&&resumeState!=="pending");
 chip.hidden=!tempState&&!resumeState&&!plan?.deviating&&!plan?.override_until&&!unconfirmed;
 chip.textContent=resumeState==="pending"?"Hervatten bezig":resumeState==="failed"||tempState==="failed"?"Niet bevestigd":tempState==="pending"?"Tijdelijk instellen…":plan?.deviating?"Afwijking gedetecteerd":unconfirmed?"Nog niet toegepast":"Tijdelijk actief";
 chip.className="status-chip"+(plan?.deviating||unconfirmed?" warning":"");
 $("overrideInfo").textContent=paused?"De raampauze is actief. Het programma hervat twee minuten nadat het raam gesloten is.":overrideExplanation(plan);
 bounds($("overrideTemp"),e);
 if(!document.activeElement?.matches("#overrideTemp")&&!$("overrideTemp").dataset.edited)setTemperatureInput($("overrideTemp"),overrideInputValue(state.plans?.[draft.entity],e?.target,profile().base));
 $("override").disabled=!plan?.available;$("resume").disabled=!canResume(plan);
 $("resume").textContent=resumeState==="pending"?"Hervatten…":resumeState==="failed"?"Opnieuw hervatten":"Schema hervatten";
 renderDuration();
}
function chooseDay(i,expand=false){
 selectedDay=i;
 if(expand)$("dayPanel").open=true;
 renderWeek();renderDay();
 if(expand)$("dayPanel").scrollIntoView({block:"nearest"});
}
function validTimeBlock(b){return Number.isInteger(b.start)&&Number.isInteger(b.end)&&b.end>b.start&&b.start>=0&&b.end<=1440}
function baseRanges(blocks){
 const sorted=blocks.filter(validTimeBlock).slice().sort((a,b)=>a.start-b.start);
 const gaps=[];let end=0;
 for(const b of sorted){if(b.start>end)gaps.push([end,b.start]);end=Math.max(end,b.end)}
 if(end<1440)gaps.push([end,1440]);return gaps;
}
// Keep the existing data format, including schedules using exact minutes.
function sortedBlocks(blocks){return blocks.slice().sort((a,b)=>a.start-b.start)}
function clamp(n,lo,hi){return Math.min(hi,Math.max(lo,n))}
function newRangeForGap(gap,at=gap[0]){
 const [lo,hi]=gap,duration=Math.min(60,hi-lo);
 if(duration<=0)return null;
 const start=clamp(Math.round(at/15)*15,lo,hi-duration);
 return {start,end:start+duration};
}
function defaultNewRange(blocks){
 const gaps=baseRanges(blocks);
 const morning=gaps.map(([lo,hi])=>[Math.max(lo,360),hi]).find(([lo,hi])=>hi-lo>=60);
 const gap=morning||gaps.find(([lo,hi])=>hi-lo>=60)||gaps.sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]))[0];
 return gap?newRangeForGap(gap):null;
}
function dragBounds(blocks,block){
 if(!validTimeBlock(block))return null;
 let lo=0,hi=1440;
 for(const b of blocks){if(b===block)continue;
  if(!validTimeBlock(b)||b.start<block.end&&b.end>block.start)return null;
  if(b.end<=block.start)lo=Math.max(lo,b.end);
  if(b.start>=block.end)hi=Math.min(hi,b.start);
 }
 return {lo,hi};
}
function draggedRange(original,bounds,mode,deltaMinutes){
 const delta=Math.round(deltaMinutes/15)*15,length=original.end-original.start;
 const minLength=Math.min(15,length);
 if(mode==="start")return {start:clamp(original.start+delta,bounds.lo,original.end-minLength),end:original.end};
 if(mode==="end")return {start:original.start,end:clamp(original.end+delta,original.start+minLength,bounds.hi)};
 const start=clamp(original.start+delta,bounds.lo,bounds.hi-length);
 return {start,end:start+length};
}
function validateBlockEdit(block,others,entity){
 if(!validTimeBlock(block))return "Kies geldige tijden binnen één dag. De eindtijd moet na de begintijd liggen.";
 const min=entity?.min??5,max=entity?.max??30,step=entity?.step??.5,t=block.temp;
 if(!Number.isFinite(t)||t<min||t>max)return "Kies een temperatuur tussen "+temperatureText(min)+" en "+temperatureText(max)+" °C.";
 if(Math.abs(t*2-Math.round(t*2))>1e-6&&Math.abs((t-min)/step-Math.round((t-min)/step))>1e-6)return "Gebruik halve graden of een temperatuurstap van jouw thermostaat.";
 if(others.some(b=>block.start<b.end&&block.end>b.start))return "Dit tijdvak overlapt een ander tijdvak. Pas de begin- of eindtijd aan.";
 return "";
}
function setSegmentGeometry(seg,b){
 seg.style.left=b.start/1440*100+"%";seg.style.width=(b.end-b.start)/1440*100+"%";
}
function timeRangeText(b){return timeText(b.start)+" – "+timeText(b.end)}
function currentMarker(){
 if(!state.time)return {day:-1,minute:null};
 const parts=new Intl.DateTimeFormat("en-GB",{timeZone:state.timezone,weekday:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(state.time));
 const get=t=>parts.find(p=>p.type===t)?.value;
 return {day:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].indexOf(get("weekday")),minute:Number(get("hour"))*60+Number(get("minute"))};
}
function timelineClickAllowed(){return !busy&&!activeDrag&&Date.now()>=ignoreTimelineClickUntil}
function attachBlockDrag(seg,track,day,block){
 let gesture=null;
 function finish(ev,cancel){
  if(!gesture||gesture.id!==ev.pointerId)return;
  const g=gesture;gesture=null;activeDrag=null;
  if(!g.moved){return}
  ignoreTimelineClickUntil=Date.now()+350;
  if(!cancel&&g.draft===draft&&g.profile===selectedProfile&&profile().days[day].includes(block)){
   if(g.next.start!==block.start||g.next.end!==block.end){
    block.start=g.next.start;block.end=g.next.end;profile().days[day]=sortedBlocks(profile().days[day]);selectedDay=day;mark();
   }
  }
  renderWeek();renderDay();
 }
 seg.onpointerdown=ev=>{
  if(ev.button!==0||ev.isPrimary===false||busy||activeDrag||$("blockDialog").open)return;
  const bounds=dragBounds(profile().days[day],block),width=track.getBoundingClientRect().width;
  if(!bounds||!width)return;
  const original={start:block.start,end:block.end},mode=ev.target?.dataset?.dragMode||"move";
  gesture={id:ev.pointerId,x:ev.clientX,y:ev.clientY,width,mode,bounds,original,next:original,moved:false,draft,profile:selectedProfile};
  activeDrag=gesture;
  try{seg.setPointerCapture(ev.pointerId)}catch{gesture=null;activeDrag=null}
 };
 seg.onpointermove=ev=>{
  if(!gesture||gesture.id!==ev.pointerId)return;
  const g=gesture,dx=ev.clientX-g.x,dy=ev.clientY-g.y;
  if(!g.moved){if(Math.abs(dx)<6||Math.abs(dx)<Math.abs(dy))return;g.moved=true;seg.classList.add("dragging");}
  if(ev.cancelable)ev.preventDefault();
  g.next=draggedRange(g.original,g.bounds,g.mode,dx*1440/g.width);
  setSegmentGeometry(seg,g.next);
  seg.title=timeRangeText(g.next)+" · "+displayTemp(block.temp);
  const preview=track.querySelector(".drag-preview");
  if(preview){preview.hidden=false;preview.textContent=timeRangeText(g.next)+" · "+displayTemp(block.temp)}
 };
 seg.onpointerup=ev=>finish(ev,false);
 seg.onpointercancel=ev=>finish(ev,true);
 seg.onlostpointercapture=ev=>finish(ev,true);
}
function makeTimeline(day,expanded=false,marker=currentMarker()){
 const track=node("div",null,"track"+(expanded?" day-track":""));track.dataset.day=String(day);
 const blocks=profile().days[day];
 for(let n=1;n<(expanded?12:4);n++){
  const line=node("span",null,"trackline");line.style.left=(n*100/(expanded?12:4))+"%";track.append(line);
 }
 for(const gap of baseRanges(blocks)){
  const [start,end]=gap,base=node("button",null,"base-segment");base.type="button";setSegmentGeometry(base,{start,end});
  base.title=timeRangeText({start,end})+" · Basis "+displayTemp(profile().base)+" · Tijdvak toevoegen";
  base.setAttribute("aria-label",days[day]+" "+base.title);
  base.append(node("span",displayTemp(profile().base),"base-label"));
  base.onclick=ev=>{
   if(!timelineClickAllowed())return;
   const rect=track.getBoundingClientRect(),at=ev.detail===0||!rect.width?start:(ev.clientX-rect.left)*1440/rect.width;
   openBlockEditor(day,null,newRangeForGap(gap,at));
  };
  track.append(base);
 }
 for(const b of sortedBlocks(blocks)){
  if(!validTimeBlock(b))continue;
  const seg=node("button",null,"segment");seg.type="button";setSegmentGeometry(seg,b);
  seg.title=timeRangeText(b)+" · "+displayTemp(b.temp);seg.setAttribute("aria-label",days[day]+" "+seg.title+" bewerken");
  const left=node("span",null,"resize-handle resize-start");left.dataset.dragMode="start";left.setAttribute("aria-hidden","true");
  const right=node("span",null,"resize-handle resize-end");right.dataset.dragMode="end";right.setAttribute("aria-hidden","true");
  seg.append(left,node("span",displayTemp(b.temp),"segment-label"),right);
  seg.onclick=()=>{if(timelineClickAllowed())openBlockEditor(day,b)};
  attachBlockDrag(seg,track,day,b);track.append(seg);
 }
 if(day===marker.day&&marker.minute!==null){const l=node("span",null,"nowline");l.style.left=marker.minute/1440*100+"%";track.append(l)}
 const preview=node("span",null,"drag-preview");preview.hidden=true;track.append(preview);
 return track;
}
function updateCurrentMarkers(){
 const marker=currentMarker();
 for(const track of document.querySelectorAll("#week .track, #dayTimeline .track")){
  const previous=track.querySelector(".nowline");
  if(Number(track.dataset.day)!==marker.day||marker.minute===null){previous?.remove();continue}
  const line=previous||node("span",null,"nowline");line.style.left=marker.minute/1440*100+"%";if(!previous)track.append(line);
 }
}
function renderWeek(){
 if(!draft||activeDrag)return;
 const wrap=$("week");wrap.replaceChildren();$("baseLegend").textContent="Basis "+displayTemp(profile().base);
 $("baseSummary").textContent=profileNames[selectedProfile]+" · "+displayTemp(profile().base);
 const marker=currentMarker();
 for(let i=0;i<7;i++){
  const row=node("div",null,"weekrow"+(selectedDay===i?" selected-day":""));
  const label=node("button",days[i].slice(0,2),"weekday"+(selectedDay===i?" active":""));label.type="button";label.setAttribute("aria-label",days[i]);label.setAttribute("aria-pressed",String(selectedDay===i));
  label.onclick=()=>chooseDay(i,true);row.append(label,makeTimeline(i,false,marker));wrap.append(row);
 }
}
function renderDay(){
 if(!draft||activeDrag)return;
 $("dayTitle").textContent=days[selectedDay];$("dayTabs").replaceChildren();
 days.forEach((d,i)=>{const b=node("button",d.slice(0,2),i===selectedDay?"active":"");b.type="button";b.setAttribute("aria-label",d);b.setAttribute("aria-pressed",String(i===selectedDay));b.onclick=()=>chooseDay(i);$("dayTabs").append(b)});
 const timeline=$("dayTimeline"),key=draft.entity+":"+selectedProfile+":"+selectedDay;
 const scroll=timeline.dataset.key===key?timeline.scrollLeft:0;timeline.dataset.key=key;
 const inner=node("div",null,"day-timeline-inner"),axis=node("div",null,"day-axis");
 for(let hour=0;hour<=24;hour+=2)axis.append(node("span",String(hour).padStart(2,"0")));
 inner.append(axis,makeTimeline(selectedDay,true));timeline.replaceChildren(inner);timeline.scrollLeft=scroll;
 const wrap=$("blocks"),blocks=sortedBlocks(profile().days[selectedDay]);wrap.replaceChildren();
 $("dayCount").textContent=blocks.length===1?"1 tijdvak":blocks.length+" tijdvakken";
 if(!blocks.length)wrap.append(node("p","Geen tijdvakken. Tik in de grijze tijdlijn of voeg een tijdvak toe.","muted empty-day"));
 for(const b of blocks){
  const button=node("button",null,"day-block");button.type="button";
  button.append(node("span","", "block-color"),node("strong",timeRangeText(b),"block-times"),node("span",displayTemp(b.temp),"block-temperature-value"),node("span","›","block-chevron"));
  button.setAttribute("aria-label",timeRangeText(b)+" · "+displayTemp(b.temp)+" bewerken");
  button.onclick=()=>openBlockEditor(selectedDay,b);wrap.append(button);
 }
}
function suggestedTemperature(){
 const e=entityFor(draft.entity),base=Number.isFinite(profile().base)?profile().base:19;
 return halfDegreeStep(base+1.5,1,e?.min??5,e?.max??30,base);
}
function updateBlockPreview(){
 const start=parseTime($("blockStart").value),end=parseTime($("blockEnd").value),temp=parseTemperature($("blockTemperature").value);
 const block={start,end,temp},seg=$("blockPreviewSegment");
 seg.hidden=!validTimeBlock(block);
 if(validTimeBlock(block)){setSegmentGeometry(seg,block);seg.textContent=displayTemp(temp);$("blockPreviewDuration").textContent=formatDuration(end-start)}
 else $("blockPreviewDuration").textContent="—";
 $("blockError").hidden=true;
}
function openBlockEditor(day,block=null,range=null){
 if(!draft||busy||$("blockDialog").open)return;
 const chosen=profile().days[day];
 if(!block&&chosen.length>=48){notify("Maximaal 48 tijdvakken per dag.",true);return}
 const value=block||{...(range||defaultNewRange(chosen)),temp:suggestedTemperature()};
 if(!validTimeBlock(value)){notify("Er is geen vrij tijdvak. Pas een bestaand blok aan.",true);return}
 blockEdit={draft,profile:selectedProfile,day,block};
 chooseDay(day);
 $("blockDialogTitle").textContent=block?"Tijdvak bewerken":"Tijdvak toevoegen";
 $("blockDialogContext").textContent=zoneLabel(draft)+" · "+days[day]+" · "+profileNames[selectedProfile];
 $("blockStart").value=timeText(value.start);$("blockEnd").value=timeText(value.end);
 bounds($("blockTemperature"),entityFor(draft.entity));setTemperatureInput($("blockTemperature"),value.temp);
 $("blockDelete").hidden=!block;$("blockApply").textContent=block?"Toepassen":"Toevoegen";updateBlockPreview();
 $("blockDialog").showModal();
}
function saveBlockEdit(){
 if(!blockEdit||blockEdit.draft!==draft||blockEdit.profile!==selectedProfile)return;
 const {day,block}=blockEdit,blocks=profile().days[day];
 const next={start:parseTime($("blockStart").value),end:parseTime($("blockEnd").value),temp:parseTemperature($("blockTemperature").value)};
 const error=validateBlockEdit(next,blocks.filter(b=>b!==block),entityFor(draft.entity));
 if(error){$("blockError").textContent=error;$("blockError").hidden=false;return}
 if(block)Object.assign(block,next);else blocks.push(next);
 profile().days[day]=sortedBlocks(blocks);mark();$("blockDialog").close();renderWeek();renderDay();
}
function renderHeatRate(){
 const rate=state.heat_rates?.[draft.entity];
 $("heatRate").textContent=draft.preheat?(rate?"Geleerd voor deze kamer · "+Math.round(rate)+" min per graad":"Eerste schatting · 30 min per graad"):"";
}
function render(){renderZones();$("editor").hidden=!draft;if(!draft)return;renderLinks();$("preheat").value=String(draft.preheat||0);renderName(true);const e=entityFor(draft.entity);bounds($("base"),e);setTemperatureInput($("base"),profile().base);$("enabled").checked=draft.enabled;$("remove").hidden=!state.zones.some(z=>z.entity===draft.entity);syncSaveButtons();$("overrideTemp").dataset.edited="";setTemperatureInput($("overrideTemp"),overrideInputValue(state.plans?.[draft.entity],e?.target,profile().base));renderStatus();renderProfileTabs();renderWeek();renderDay()}
function openAdd(){if(!canLeave())return;const choices=state.entities.filter(e=>!state.zones.some(z=>z.entity===e.entity));if(!choices.length){notify("Geen ongebruikte verwarmingszones beschikbaar.",true);return}$("entity").replaceChildren();choices.forEach(e=>{const o=node("option",cleanFriendlyName(e.name,e.entity)+" · "+e.entity);o.value=e.entity;$("entity").append(o)});$("addDialog").showModal()}
$("add").onclick=openAdd;$("emptyAdd").onclick=openAdd;
$("addDialog").addEventListener("close",()=>{if($("addDialog").returnValue==="default"){const e=entityFor($("entity").value);if(e){setDraft(makeDraft(e));mark()}}});
$("name").oninput=()=>{draft.name=$("name").value;mark();renderName();renderZones()};
$("autoName").onchange=()=>{draft.name_mode=$("autoName").checked?"auto":"custom";if(draft.name_mode==="auto")draft.name=automaticName(draft);mark();renderName(true);renderZones();if(draft.name_mode==="custom")$("name").focus()};
setupTemperatureInput($("base"),"Basistemperatuur",value=>{profile().base=value;mark();renderWeek();renderDay()});
$("preheat").onchange=()=>{
 draft.preheat=Number($("preheat").value);
 renderHeatRate();mark();
};
$("enabled").onchange=()=>{draft.enabled=$("enabled").checked;mark()};
for(const id of ["overrideSection","weekPanel","dayPanel","basePanel"]){
 const panel=$(id),key="heating-planner.panel."+id;
 try{const saved=localStorage.getItem(key);if(saved!==null)panel.open=saved==="open"}catch{}
 panel.addEventListener("toggle",()=>{
  try{localStorage.setItem(key,panel.open?"open":"closed")}catch{}
 });
}
$("newBlock").onclick=()=>openBlockEditor(selectedDay);
$("saveSchedule").onclick=()=>$("save").click();
setupTemperatureInput($("blockTemperature"),"Temperatuur tijdvak",updateBlockPreview);
for(const id of ["blockStart","blockEnd"])$(id).oninput=updateBlockPreview;
for(const b of $("blockDialog").querySelectorAll("[data-time]"))b.onclick=()=>{
 const input=$(b.dataset.time),value=parseTime(input.value);
 const fallback=b.dataset.time==="blockStart"?360:420;
 input.value=timeText(clamp((value??fallback)+Number(b.dataset.step),b.dataset.time==="blockStart"?0:1,b.dataset.time==="blockStart"?1439:1440));
 updateBlockPreview();
};
$("blockForm").onsubmit=ev=>{ev.preventDefault();saveBlockEdit()};
$("blockCancel").onclick=()=>$("blockDialog").close();
$("blockDelete").onclick=()=>{
 if(!blockEdit||blockEdit.draft!==draft||blockEdit.profile!==selectedProfile||!blockEdit.block)return;
 const {day,block}=blockEdit;profile().days[day]=profile().days[day].filter(b=>b!==block);
 mark();$("blockDialog").close();renderWeek();renderDay();
};
$("blockDialog").addEventListener("close",()=>{blockEdit=null});
$("copyDay").onclick=()=>{$("destinations").replaceChildren();days.forEach((d,i)=>{if(i===selectedDay)return;const l=node("label"),c=node("input");c.type="checkbox";c.value=i;l.append(c,node("span",d));$("destinations").append(l)});$("copyDialog").returnValue="";$("copyDialog").showModal()};
for(const b of $("copyShortcuts").querySelectorAll("button"))b.onclick=()=>{
 const group=b.dataset.days;for(const c of $("destinations").querySelectorAll("input")){const day=Number(c.value);c.checked=group==="all"||group==="weekdays"&&day<5||group==="weekend"&&day>=5;}
};
$("copyDialog").addEventListener("close",()=>{if($("copyDialog").returnValue==="default"){const chosen=$("destinations").querySelectorAll(":checked");if(chosen.length){for(const c of chosen)profile().days[Number(c.value)]=clone(profile().days[selectedDay]);mark();renderWeek();renderDay()}}});
async function mutate(fn){if(busy)return;busy=true;try{await fn()}catch(e){notify(e.message,true)}finally{busy=false}}
function validDraft(){if(!draft.name.trim())throw Error("Vul een naam in.");for(const [key,p] of Object.entries(draft.profiles)){const name=profileNames[key];if(!Number.isFinite(p.base))throw Error(name+": vul een basistemperatuur in.");for(let i=0;i<7;i++){const blocks=p.days[i];for(const b of blocks){if(!Number.isFinite(b.start)||!Number.isFinite(b.end)||b.start>=b.end||!Number.isFinite(b.temp))throw Error(name+" · "+days[i]+": controleer tijden (uu:mm) en temperatuur.")}const ordered=[...blocks].sort((a,b)=>a.start-b.start);for(let j=1;j<ordered.length;j++){if(ordered[j-1].end>ordered[j].start)throw Error(name+" · "+days[i]+": tijdvakken overlappen.")}}}}
$("save").onclick=()=>mutate(async()=>{
 validDraft();
 const editing=draft,payload=clone(editing);
 if(payload.enabled&&!payload.expected_zone?.enabled&&!confirm("Het schema kan vanaf nu direct de gewenste temperatuur aanpassen. Activeren?"))return;
 if(state.windows?.[payload.entity]?.paused&&!payload.enabled&&!confirm("Bij pauzeren blijft de lage raamtemperatuur ingesteld. Wil je het schema uitschakelen?"))return;
 const result=await request("zone",payload);
 const saved=result.zone;
 if(!saved)throw Error("Geen zone teruggekregen. Herlaad de pagina om de opgeslagen versie te controleren.");
 const index=state.zones.findIndex(z=>z.entity===saved.entity);
 if(index<0)state.zones.push(saved);else state.zones[index]=saved;
 if(editing===draft){
  const changed=JSON.stringify(editing)!==JSON.stringify(payload);
  if(changed){editing.expected_zone=clone(saved);mark()}
  else{dirty=false;draft=prepareDraft(saved);render()}
  notify(changed?"Schema opgeslagen. Er staan nog nieuwere wijzigingen klaar.":"Weekprogramma’s opgeslagen.");
 }
 await refresh();if(editing!==draft&&draft?.entity===saved.entity&&!dirty)renderLinks();
});
$("cancel").onclick=()=>{if(canLeave()){const z=state.zones.find(z=>z.entity===draft.entity)||state.zones[0];draft=z?prepareDraft(z):null;dirty=false;render()}};
$("remove").onclick=()=>mutate(async()=>{if(!confirm(state.windows?.[draft.entity]?.paused?"Zone verwijderen? De lage raamtemperatuur blijft ingesteld.":"Zone verwijderen? De huidige thermostaatinstelling blijft staan."))return;await request("delete",{entity:draft.entity});draft=null;dirty=false;state=await request("state");if(state.zones.length){draft=prepareDraft(state.zones[0]);selectedProfile=state.mode?.active||"home"}render();notify("Zone verwijderd.")});
setupTemperatureInput($("overrideTemp"),"Tijdelijke temperatuur",()=>{$("overrideTemp").dataset.edited="true"});
$("duration").oninput=renderDuration;
for(const b of $("quickDurations").querySelectorAll("button"))b.onclick=()=>{$("duration").value=b.dataset.minutes;renderDuration()};
$("override").onclick=()=>mutate(async()=>{
 if(dirty)throw Error("Sla het weekprogramma eerst op.");
 const value=parseTemperature($("overrideTemp").value),entity=draft.entity;
 if(value===null)throw Error("Vul een geldige temperatuur in.");
 $("override").disabled=true;
 try{
  const result=await request("override",{entity,temp:value,minutes:Number($("duration").value)});
  resumeCheckingUntil=Date.now()+60000;
  if(draft?.entity===entity){
   // Keep the submitted value while a fresh HA state is being read.
   setTemperatureInput($("overrideTemp"),result.target??value);
   $("overrideTemp").dataset.edited="true";
  }
  await refresh();
  if(draft?.entity===entity){$("overrideTemp").dataset.edited="";} 
  notify(result.temporary_state==="confirmed"?"Tijdelijke instelling bevestigd door Home Assistant.":"Tijdelijke instelling aangevraagd; bevestiging wordt afgewacht.");
 }finally{if(draft?.entity===entity)$("override").disabled=!state.plans?.[entity]?.available}
});
$("resume").onclick=()=>mutate(async()=>{
 if(dirty)throw Error("Sla het weekprogramma eerst op.");
 $("resume").disabled=true;
 try{
  const result=await request("override",{entity:draft.entity,clear:true});
  $("overrideTemp").dataset.edited="";resumeCheckingUntil=Date.now()+60000;
  await refresh();
  notify(result.resume_state==="confirmed"?"Weekprogramma hervat; temperatuur bevestigd door Home Assistant.":"Hervatten aangevraagd; bevestiging wordt afgewacht.");
 }finally{renderStatus()}
});
$("theme").onclick=()=>{const root=document.documentElement;const dark=root.dataset.theme?root.dataset.theme==="dark":matchMedia("(prefers-color-scheme: dark)").matches;root.dataset.theme=dark?"light":"dark"};
window.addEventListener("beforeunload",e=>{if(dirty||modeDirty){e.preventDefault();e.returnValue=""}});
$("retry").onclick=refresh;
function dashboardYaml(zones,timer){
 const entities=["sensor.heating_planner_actief_programma"];
 if(timer)entities.push(timer);
 for(const zone of zones){
  const prefix="sensor.heating_planner_"+zone.entity.split(".")[1]+"_";
  entities.push(prefix+"geplande_temperatuur",prefix+"volgende_wijziging");
 }
 return ["type: entities","title: Verwarmingsplanner","show_header_toggle: false","entities:",...entities.map(e=>"  - "+e)].join("\n");
}
function renderDashboard(){
 $("dashFields").hidden=!$("dashboardOn").checked;
 $("dashYaml").value=dashboardYaml(state.zones,$("homeTimer").value);
}
$("copyDash").onclick=async()=>{
 const field=$("dashYaml");
 try{await navigator.clipboard.writeText(field.value);notify("Dashboardkaart gekopieerd.")}
 catch{field.focus();field.select();notify("De YAML is geselecteerd. Kies Kopieer.")}
};
for(const id of ["homeTimer","dashboardOn"])$(id).onchange=()=>{modeDirty=true;renderDashboard()};
function showReturnFields(){
 $("localDates").hidden=!!$("returnHelper").value;
 $("returnTip").hidden=!$("returnHelper").value;
}
$("returnHelper").onchange=()=>{modeDirty=true;showReturnFields()};
$("tripOn").onchange=()=>{modeDirty=true;$("tripFields").hidden=!$("tripOn").checked};
for(const id of ["tripStart","tripEnd","tripHours"])$(id).oninput=()=>{modeDirty=true};
$("statusHelper").onchange=()=>{modeDirty=true;updateMappings("","")};
$("manualHoldMinutes").oninput=()=>{modeDirty=true;renderManualHoldDuration()};
for(const id of ["manualMode","awayValue","vacationValue","vacationHelper"])$(id).onchange=()=>{modeDirty=true};
$("saveMode").onclick=()=>mutate(async()=>{
 if(dirty)throw Error("Sla de wijzigingen aan de zone eerst op.");
 const settings={manual:$("manualMode").value,status_entity:$("statusHelper").value,away_value:$("awayValue").value||"Afwezig",vacation_value:$("vacationValue").value,vacation_entity:$("vacationHelper").value,manual_hold_minutes:Number($("manualHoldMinutes").value)};
 settings.dashboard=$("dashboardOn").checked;
 settings.home_timer=$("homeTimer").value;
 settings.expected_trip=originalTrip;
 settings.trip=null;
 if($("tripOn").checked&&$("returnHelper").value){
  settings.return_entity=$("returnHelper").value;
  settings.return_hours=Number($("tripHours").value);
 }else if($("tripOn").checked){
  const start=$("tripStart").value,end=$("tripEnd").value,hours=Number($("tripHours").value);
  if(!start||!end||start>=end)throw Error("Kies een vertrek en een latere terugkomst.");
  const old=state.mode.settings.trip;
  settings.trip=old&&old.start===start&&old.end===end&&old.hours===hours?old:{start,end,hours};
 }
 if(!confirm("Deze instelling geldt voor alle actieve zones. Doorgaan?"))return;
 await request("settings",settings);modeDirty=false;await refresh();notify("Programma-instellingen opgeslagen. Binnen ongeveer 15 seconden schakelt de planner indien nodig om.")
});
window.addEventListener("pageshow",()=>refresh());
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh()});
refresh();setInterval(()=>{if((loading||Date.now()<resumeCheckingUntil||Object.values(state.plans||{}).some(p=>p.resume_state==="pending"||p.temporary_state==="pending"))&&!document.hidden)refresh()},5000);setInterval(()=>{if(!document.hidden)refresh()},20000);

