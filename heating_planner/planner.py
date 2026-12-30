"""Local climate scheduler. No cloud services or arbitrary HA API proxy."""
import datetime as dt
import base64
import hashlib
import html
import json
import logging
import math
import os
import re
import secrets
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from copy import deepcopy
from contextlib import contextmanager

LOG = logging.getLogger("heating-planner")
DAY = 1440
ENTITY = re.compile(r"climate\.[a-z0-9_]+\Z")
WEB = Path(__file__).parent / "web"
DAYS = ("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag")
PROFILES = ("home", "away", "vacation")
RESUME_MAX_ATTEMPTS = 3
RESUME_RETRY_SECONDS = 15
DEFAULT_SETTINGS = {"manual": "home", "status_entity": "", "away_value": "Afwezig",
                    "vacation_value": "", "vacation_entity": "", "manual_hold_minutes": 60}
HELPER = re.compile(r"(?:input_select|input_boolean|input_datetime|timer)\.[a-z0-9_]+\Z")


def temp(value, minimum=5, maximum=30, step=.5):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError("Ongeldige temperatuur.")
    if not minimum <= value <= maximum:
        raise ValueError(f"Temperatuur moet tussen {minimum:g} en {maximum:g} °C liggen.")
    # Allow half-degree setpoints even if a climate entity advertises coarser UI steps.
    # Preserve previously supported finer increments as well, without changing range limits.
    on_half_degree = abs(value*2 - round(value*2)) <= 1e-6
    on_device_step = abs((value-minimum)/step - round((value-minimum)/step)) <= 1e-6
    if not on_half_degree and not on_device_step:
        raise ValueError(f"Gebruik halve graden of temperatuurstappen van {step:g} °C.")
    return float(value)

def valid_climate(state):
    a=state.get("attributes", {})
    return ENTITY.fullmatch(state.get("entity_id","")) and ("heat" in a.get("hvac_modes",[]) or "auto" in a.get("hvac_modes",[])) and isinstance(a.get("temperature"), (int,float)) and bool(int(a.get("supported_features",0)) & 1)

def limits(state):
    a=state["attributes"]
    return max(5,float(a.get("min_temp",5))), min(30,float(a.get("max_temp",30))), float(a.get("target_temp_step") or .5)

def validate_zone(raw, state):
    if not isinstance(raw,dict) or not isinstance(raw.get("entity"),str) or not ENTITY.fullmatch(raw["entity"]):
        raise ValueError("Selecteer een thermostaat.")
    if raw["entity"] != state.get("entity_id") or not valid_climate(state):
        raise ValueError("Deze thermostaat heeft geen ondersteund verwarmingssetpoint.")
    lo,hi,step=limits(state)
    name=raw.get("name")
    if not isinstance(name,str) or not name.strip() or len(name)>80:
        raise ValueError("Geef de zone een korte naam.")
    enabled=raw.get("enabled")
    if not isinstance(enabled,bool):
        raise ValueError("Ongeldige status.")
    profiles=raw.get("profiles")
    if profiles is None:
        # Legacy clients and 0.2.0 data: all new profiles start as copies.
        profiles={mode:raw for mode in PROFILES}
    if not isinstance(profiles,dict) or set(profiles)!=set(PROFILES):
        raise ValueError("Maak voor elk van de drie programma's een weekschema.")
    zone={"entity":raw["entity"],"name":name.strip(),"enabled":enabled,
          "profiles":{mode:validate_profile(profiles[mode],lo,hi,step) for mode in PROFILES}}
    if "name_mode" in raw:
        if raw["name_mode"] not in ("auto","custom"):
            raise ValueError("Ongeldige naaminstelling.")
        zone["name_mode"]=raw["name_mode"]
    lead=raw.get("preheat",0)
    if type(lead)!=int or lead not in (0,15,30,45,60,90,120):
        raise ValueError("Ongeldige voorverwarmtijd.")
    if lead:zone["preheat"]=lead
    return zone

def validate_profile(raw,lo,hi,step):
    if not isinstance(raw,dict):
        raise ValueError("Ongeldig programma.")
    schedule=raw.get("days")
    if not isinstance(schedule,list) or len(schedule)!=7:
        raise ValueError("Het weekprogramma moet zeven dagen bevatten.")
    days=[]
    for blocks in schedule:
        if not isinstance(blocks,list) or len(blocks)>48:
            raise ValueError("Maximaal 48 tijdvakken per dag.")
        clean=[]
        for block in blocks:
            if not isinstance(block,dict):
                raise ValueError("Ongeldig tijdvak.")
            start,end=block.get("start"),block.get("end")
            if type(start) is not int or type(end) is not int or not 0<=start<end<=DAY:
                raise ValueError("Een tijdvak moet binnen één dag vallen en eindigen na de begintijd.")
            clean.append({"start":start,"end":end,"temp":temp(block.get("temp"),lo,hi,step)})
        clean.sort(key=lambda b:b["start"])
        if any(a["end"]>b["start"] for a,b in zip(clean,clean[1:])):
            raise ValueError("Tijdvakken mogen niet overlappen.")
        days.append(clean)
    return {"base":temp(raw.get("base"),lo,hi,step),"days":days}

def profile_for(zone, mode):
    return zone.get("profiles",{}).get(mode,zone)

def interval_key(date, start, scheduled, mode):
    key=f'{date.isoformat()}:{start}:{scheduled:g}'
    return key if mode=="home" else mode+':'+key

def legacy_segment_key(zone, now, mode):
    """Recognize the applied interval written by versions up to 0.3.4."""
    current=now.hour*60 + now.minute
    profile=profile_for(zone,mode)
    periods=profile["days"][now.weekday()]
    edges={0,DAY,*[b[k] for b in periods for k in ("start","end")]}
    start=max(e for e in edges if e<=current)
    scheduled=next((b["temp"] for b in periods if b["start"]<=current<b["end"]),profile["base"])
    return interval_key(now.date(),start,scheduled,mode)

def segment(zone, now, mode="home"):
    """Use actual weekly time-block edges, never an artificial midnight boundary."""
    current=now.hour*60 + now.minute
    profile=profile_for(zone,mode)
    periods=profile["days"][now.weekday()]
    scheduled=next((b["temp"] for b in periods if b["start"]<=current<b["end"]),profile["base"])
    edges={offset*DAY+b[k] for offset in range(-7,8)
           for b in profile["days"][(now.weekday()+offset)%7] for k in ("start","end")}
    if not edges:
        key=f"constant:{scheduled:g}"
        return (key if mode=="home" else mode+":"+key),scheduled,None
    start=max(e for e in edges if e<=current)
    end=min(e for e in edges if e>current)
    date=now.date()+dt.timedelta(days=start//DAY)
    key=interval_key(date,start%DAY,scheduled,mode)
    boundary=dt.datetime.combine(now.date(),dt.time(0),tzinfo=now.tzinfo)+dt.timedelta(minutes=end)
    return key,scheduled,boundary


def local_instant(value,tz):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d",value):
        raise ValueError("Kies datum en tijd in de tijdzone van Home Assistant.")
    try:
        date=dt.datetime.fromisoformat(value).replace(tzinfo=tz)
        if not 2000<=date.year<=2100:raise ValueError
    except ValueError:
        raise ValueError("Controleer de gekozen datum en tijd.")
    if date.utcoffset()!=date.replace(fold=1).utcoffset():
        raise ValueError("Kies een tijd buiten de overgang tussen zomer- en wintertijd.")
    return int(date.timestamp())

def validate_trip(raw,now):
    if not isinstance(raw,dict):raise ValueError("Controleer de vakantieplanning.")
    start=local_instant(raw.get("start"),now.tzinfo)
    end=local_instant(raw.get("end"),now.tzinfo)
    lead=raw.get("hours")
    if type(lead)!=int or lead not in (0,1,2,3,4,6,8,12,24):
        raise ValueError("Kies de maximale opwarmtijd.")
    if end<=max(start,now.timestamp()):
        raise ValueError("Terugkomst moet na vertrek en in de toekomst liggen.")
    return dict(start=raw["start"],end=raw["end"],hours=lead,departure=start,arrival=end)

def resolved_trip(settings,states,now):
    helper=settings.get("return_entity")
    if not helper:return settings.get("trip")
    if not now or states.get(settings.get("vacation_entity"),{}).get("state")!="on":return None
    value=states.get(helper,{}).get("state")
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d)?",value):return None
    try:
        arrival=local_instant(value[:16].replace(" ","T"),now.tzinfo)
    except ValueError:return None
    if now.timestamp()>=arrival+7200:return None
    return {"departure":0,"arrival":arrival,"hours":settings["return_hours"]}

def program(settings,states,previous,now):
    mode,warning=selected_mode(settings,states,previous)
    trip=resolved_trip(settings,states,now)
    if now and trip and trip["departure"]<=now.timestamp()<trip["arrival"]+7200:
        if now.timestamp()<trip["arrival"]:
            return "vacation",None
        return "home",None
    if settings.get("return_entity") and states.get(settings["vacation_entity"],{}).get("state")=="on":
        return "vacation","Controleer de terugkomst op je dashboard. De tijd ontbreekt, is verstreken of valt in de klokwisseling."
    timer=settings.get("home_timer")
    if timer and states.get(timer,{}).get("state")=="active":
        return "home",None
    return mode,warning

def return_block(zone,now,mode,trip):
    if mode!="vacation" or not trip or not trip["departure"]<=now.timestamp()<trip["arrival"]:
        return None
    remaining=trip["arrival"]-now.timestamp()
    if remaining>trip["hours"]*3600:return None
    arrival=dt.datetime.fromtimestamp(trip["arrival"],now.tzinfo)
    target=segment(zone,arrival,"home")[1]
    return f'return:{trip["arrival"]}:{target:g}',target,arrival

def early_block(zone,now,mode,regular):
    """Only advance an actual upward home block, never the return to base."""
    key,target,edge=regular
    if mode!="home" or not zone.get("preheat") or not edge:
        return None
    remaining=edge.timestamp()-now.timestamp()
    if not 0<remaining<=60*zone["preheat"]:
        return None
    # Ignore nonexistent local start times in the spring DST gap.
    if dt.datetime.fromtimestamp(edge.timestamp(),edge.tzinfo)!=edge:
        return None
    blocks=profile_for(zone,mode)["days"][edge.weekday()]
    for block in blocks:
        if block["start"]==edge.hour*60+edge.minute and block["temp"]>target:
            return f'early:{key}:{edge.timestamp()}:{block["temp"]}',block["temp"],edge
    return None

def effective_segment(zone,now,mode,applied,trip=None):
    returning=return_block(zone,now,mode,trip)
    if returning and applied==returning[0]:return returning
    regular=segment(zone,now,mode)
    early=early_block(zone,now,mode,regular)
    return early if early and applied==early[0] else regular

def measured(state):
    value=state.get("attributes",{}).get("current_temperature")
    return value if type(value) in (float,int) and -20<=value<=50 else None

def plan_view(zone, state, now, applied, override, mode="home", manual_hold=None, pending_resume=None, trip=None):
    """Describe actual vs planned setpoints without inferring the source of a change."""
    key, scheduled, next_boundary = effective_segment(zone,now,mode,applied,trip)
    override = override if override and override["until"] > now.timestamp() else None
    target = override["temp"] if override else scheduled
    effective_key = f'override:{override["until"]}' if override else key
    actual = state.get("attributes", {}).get("temperature") if state else None
    available = bool(state) and state.get("state") in ("heat", "auto")
    applied_now = applied == effective_key or (not override and applied == legacy_segment_key(zone,now,mode))
    mismatch = bool(zone["enabled"] and available and applied_now and
                    isinstance(actual, (float, int)) and abs(actual - target) > 1e-5)
    manual_until=(manual_hold["until"] if manual_hold and not override and next_boundary is None
                  and manual_hold.get("key")==key and mismatch else None)
    pending = pending_resume if pending_resume and pending_resume.get("key")==effective_key else None
    temporary = pending if pending and pending.get("kind")=="temporary" else None
    resume = pending if pending and not temporary else None
    return {
        "profile": mode,
        "scheduled": scheduled,
        "returning": key.startswith("return:") and not override,
        "preheating": key.startswith(("early:","return:")) and not override,
        "expected": target,
        "actual": actual,
        "next_boundary": next_boundary.isoformat() if next_boundary else None,
        "override_until": override["until"] if override else None,
        "manual_until": manual_until,
        "resume_state": ("failed" if resume.get("failed") else "pending") if resume else None,
        "resume_target": resume["target"] if resume else None,
        "temporary_state": ("failed" if temporary.get("failed") else "pending") if temporary else None,
        "temporary_target": temporary["target"] if temporary else None,
        "deviating": mismatch,
        "applied": applied_now,
        "available": available,
    }


def migrate_zone(zone):
    if "profiles" not in zone:
        profile={"base":zone.pop("base"),"days":zone.pop("days")}
        zone["profiles"]={mode:deepcopy(profile) for mode in PROFILES}
    return zone

def selected_mode(settings, states, previous="home"):
    """Read-only helper routing: vacation boolean has priority, unknown preserves last mode."""
    vac=settings.get("vacation_entity")
    if vac:
        value=states.get(vac,{}).get("state")
        if value=="on": return "vacation",None
        if value!="off": return previous,"Vakantie-helper niet beschikbaar; vorig programma blijft actief."
    status=settings.get("status_entity")
    if not status:
        return settings["manual"],None
    value=states.get(status,{}).get("state")
    if not isinstance(value,str) or value in ("unknown","unavailable",""):
        return previous,"Huisstatus niet beschikbaar; vorig programma blijft actief."
    if settings.get("vacation_value") and value==settings["vacation_value"]:
        return "vacation",None
    return ("away" if value==settings["away_value"] else "home"),None

def validate_settings(raw, states):
    if not isinstance(raw,dict) or raw.get("manual") not in PROFILES:
        raise ValueError("Ongeldig programma.")
    result={k:raw.get(k,d) for k,d in DEFAULT_SETTINGS.items()}
    minutes=result["manual_hold_minutes"]
    if type(minutes) is not int or not 15<=minutes<=720 or minutes%15:
        raise ValueError("Kies een standaardduur van 15 minuten tot 12 uur, in stappen van 15 minuten.")
    for key,domain in (("status_entity","input_select."),("vacation_entity","input_boolean.")):
        v=result[key]
        if not isinstance(v,str) or (v and (not HELPER.fullmatch(v) or not v.startswith(domain) or v not in states)):
            raise ValueError("Kies een geldige Home Assistant-helper.")
    status=result["status_entity"]
    for k in ("away_value","vacation_value"):
        v=result[k]
        if not isinstance(v,str) or len(v)>100:
            raise ValueError("Ongeldige huisstatus.")
    if status:
        options=states[status].get("attributes",{}).get("options",[])
        if result["away_value"] not in options:
            raise ValueError("Kies de status die Afwezig betekent.")
        if result["vacation_value"] and (result["vacation_value"] not in options or result["vacation_value"]==result["away_value"]):
            raise ValueError("Kies een aparte vakantiestatus of laat deze leeg.")
    if type(raw.get("dashboard",False)) is not bool:raise ValueError("Ongeldige dashboardkeuze.")
    if raw.get("dashboard"):result["dashboard"]=True
    timer=raw.get("home_timer","")
    if not isinstance(timer,str) or (timer and (not timer.startswith("timer.") or not HELPER.fullmatch(timer) or timer not in states)):
        raise ValueError("Kies een geldige timer.")
    if timer:result["home_timer"]=timer
    helper=raw.get("return_entity","")
    if helper:
        if not result["vacation_entity"]:raise ValueError("Kies ook je vakantie-schakelaar.")
        if not isinstance(helper,str) or not helper.startswith("input_datetime.") or not HELPER.fullmatch(helper):
            raise ValueError("Kies een datum- en tijdhelper.")
        attrs=states.get(helper,{}).get("attributes",{})
        if not (attrs.get("has_date") and attrs.get("has_time")):
            raise ValueError("De terugkomsthelper moet een datum én tijd hebben.")
        hours=raw.get("return_hours",6)
        if type(hours)!=int or hours not in (0,1,2,3,4,6,8,12,24):raise ValueError("Kies de maximale opwarmtijd.")
        result.update(return_entity=helper,return_hours=hours)
    return result

def sensor_kind(ent,state):
    attrs=state.get("attributes",{})
    kind=attrs.get("device_class")
    battery=kind=="battery" or (not kind and any(k in ent for k in ("battery","batterij")))
    if ent.startswith("binary_sensor."):
        if battery:return "low"
        if kind in (None,"window","door","opening","garage_door"):return "window"
    if ent.startswith("sensor.") and battery and attrs.get("unit_of_measurement") in ("%",None) and not ent.endswith(("_voltage","_spanning")):
        return "percent"
    return None

def percent(value):
    try:
        if isinstance(value,bool):return None
        number=float(value)
        return round(number,1) if 0<=number<=100 else None
    except (TypeError,ValueError):
        return None

def battery_view(zone,states):
    result=[]
    for ent in zone.get("batteries",[]):
        state=states.get(ent,{})
        kind=sensor_kind(ent,state)
        value=state.get("state")
        level=percent(value) if kind=="percent" else None
        low=(level<=20 if level is not None else
             value=="on" if kind=="low" and value in ("on","off") else None)
        result.append({"entity":ent,"name":state.get("attributes",{}).get("friendly_name",ent),
                       "level":level,"low":low})
    if not result:
        ent=zone["entity"]
        level=percent(states.get(ent,{}).get("attributes",{}).get("battery_level"))
        if level is not None:result.append({"entity":ent,"name":zone["name"],"level":level,"low":level<=20})
    return result

def sensor_links(raw,zone,before,states):
    for field in ("window","batteries"):
        old=(before or {}).get(field)
        value=raw.get(field,old)
        if value is None:continue
        if field=="window":
            if value=="":continue
            if not isinstance(value,str) or not value.startswith("binary_sensor.") or (value!=old and
                    (value not in states or sensor_kind(value,states[value])!="window")):
                raise ValueError("Kies een geldige raamsensor.")
        else:
            if not isinstance(value,list) or len(value)>20 or any(not isinstance(e,str) for e in value):
                raise ValueError("Kies maximaal 20 batterijsensoren.")
            value=list(dict.fromkeys(value))
            for e in value:
                if e not in (old or []) and (e not in states or sensor_kind(e,states[e]) not in ("low","percent")):
                    raise ValueError("Kies een geldige batterijsensor.")
            if not value:continue
        zone[field]=value

def dashboard_states(view):
    def item(name,value,**attrs):
        return {"state":str(value) if value is not None else "unknown",
                "attributes":{"friendly_name":name,"heating_planner_source":"local_v1",**attrs}}
    active=view["mode"]["active"]
    result={"sensor.heating_planner_actief_programma":item("Heating Planner · Programma",
        {"home":"Thuis","away":"Afwezig","vacation":"Vakantie"}[active],icon="mdi:calendar-clock")}
    for z in view["zones"]:
        e=z["entity"]
        prefix="sensor.heating_planner_"+e.split(".",1)[1]+"_"
        plan=view["plans"].get(e,{})
        paused=view["windows"].get(e,{}).get("paused")
        target=plan.get("scheduled") if not paused else None
        edge=plan.get("next_boundary")
        deadline=plan.get("override_until") or plan.get("manual_until")
        if deadline:edge=dt.datetime.fromtimestamp(deadline,dt.timezone.utc).isoformat()
        trip=view["mode"].get("trip")
        if trip and plan and view.get("time"):
            now=dt.datetime.fromisoformat(view["time"]).timestamp()
            boundary=next((x for x in (trip["departure"],trip["arrival"],trip["arrival"]+7200) if x>now),None)
            if boundary and (not edge or boundary<dt.datetime.fromisoformat(edge).timestamp()):
                edge=dt.datetime.fromtimestamp(boundary,dt.timezone.utc).isoformat()
        result[prefix+"geplande_temperatuur"]=item(z["name"]+" · Gepland",target,device_class="temperature",unit_of_measurement="°C")
        result[prefix+"volgende_wijziging"]=item(z["name"]+" · Volgende schemawisseling",edge,device_class="timestamp")
    return result

class HomeAssistant:
    def __init__(self):
        self.token=os.environ.get("SUPERVISOR_TOKEN","")
        if not self.token:
            raise RuntimeError("Geen Supervisor-token; start dit als Home Assistant-app.")
    def call(self,path,data=None,method=None):
        req=urllib.request.Request("http://supervisor/core/api/"+path,
            headers={"Authorization":"Bearer "+self.token,"Content-Type":"application/json"},
            data=None if data is None else json.dumps(data).encode(),method=method or ("GET" if data is None else "POST"))
        with urllib.request.urlopen(req,timeout=8) as response:
            return json.load(response)
    def publish(self,desired):
        existing={s["entity_id"]:s for s in self.states() if s["entity_id"].startswith("sensor.heating_planner_")}
        for eid,old in existing.items():
            if old.get("attributes",{}).get("heating_planner_source")!="local_v1":
                desired.pop(eid,None)
            elif eid not in desired:
                self.call("states/"+eid,method="DELETE")
        for eid,value in desired.items():
            old=existing.get(eid,{})
            if old.get("state")!=value["state"] or old.get("attributes")!=value["attributes"]:
                self.call("states/"+eid,value)
    def config(self):
        return self.call("config")
    def states(self):
        return self.call("states")
    def set_temp(self,entity,value):
        self.call("services/climate/set_temperature",{"entity_id":entity,"temperature":value})

class DemoHA:
    def __init__(self):
        self.items=[{"entity_id":"climate.badkamer","state":"heat","attributes":{
            "friendly_name":"Badkamer","current_temperature":19.2,"temperature":19,
            "hvac_modes":["heat","off"],"supported_features":1,"min_temp":5,"max_temp":25,
            "target_temp_step":.5}},{"entity_id":"climate.woonkamer","state":"heat","attributes":{
            "friendly_name":"Woonkamer","current_temperature":20,"temperature":20,
            "hvac_modes":["heat","off"],"supported_features":1,"min_temp":5,"max_temp":25,"target_temp_step":.5}}]
        self.items += [
            {"entity_id":"input_select.demo_status","state":"Thuis","attributes":{"friendly_name":"Huisstatus (demo)","options":["Thuis","Afwezig","Slapen","Vakantie"]}},
            {"entity_id":"input_boolean.demo_vacation","state":"off","attributes":{"friendly_name":"Vakantie (demo)"}}
        ]
        self.calls=[]
    def config(self):
        return {"time_zone":"Europe/Amsterdam","unit_system":{"temperature":"°C"}}
    def states(self):
        return deepcopy(self.items)
    def set_temp(self,entity,value):
        self.calls.append((entity,value))
        next(s for s in self.items if s["entity_id"]==entity)["attributes"]["temperature"]=value

class Planner:
    def __init__(self,ha,path):
        self.ha,self.path=ha,Path(path)
        self.lock=threading.RLock()
        self.samples={}
        self.status={}
        self.info={}
        self.data={"zones":{},"applied":{},"overrides":{}}
        if self.path.exists():
            loaded=json.loads(self.path.read_text())
            if not isinstance(loaded,dict) or not all(isinstance(loaded.get(k),dict) for k in self.data):
                raise RuntimeError("Ongeldige opslag; herstel een back-up. Er wordt niets overschreven.")
            self.data=loaded
        self.data.setdefault("mode",{"settings":deepcopy(DEFAULT_SETTINGS),"active":"home"})
        self.data["mode"]["settings"].setdefault("manual_hold_minutes",DEFAULT_SETTINGS["manual_hold_minutes"])
        self.data.setdefault("heat_rates",{})
        self.data.setdefault("events",[])
        self.data.setdefault("windows",{})
        self.data.setdefault("deviations",{})
        self.data.setdefault("manual_holds",{})
        self.data.setdefault("pending_resumes",{})
        if not isinstance(self.data["pending_resumes"],dict):
            raise RuntimeError("Ongeldige opslag van hervatverzoeken.")
        if not isinstance(self.data["manual_holds"],dict):
            raise RuntimeError("Ongeldige opslag van tijdelijke afwijkingen.")
        for zone in self.data["zones"].values():
            migrate_zone(zone)
        self.sync_zone_order()
    def event(self,ent,message,now=None):
        events=self.data["events"]
        events.insert(0,{"time":now.timestamp() if now else time.time(),"entity":ent,
                         "name":self.data["zones"].get(ent,{}).get("name","Alle zones"),"message":message})
        del events[200:]

    def window_tick(self,ent,z,states,now):
        sensor=z.get("window")
        if not sensor:return False
        windows=self.data["windows"]
        w=windows.setdefault(ent,{})
        ts=now.timestamp()
        reading=states.get(sensor,{}).get("state")
        if reading not in ("on","off"):reading="unknown"
        if w.get("reading")!=reading:
            w.update(reading=reading,since=ts)
            if reading=="unknown":self.event(ent,"Raamsensor niet beschikbaar",now)
        elapsed=ts-w["since"]
        if not w.get("paused") and reading=="on" and elapsed>=30:
            w.update(paused=True,attempts=0)
            for k in ("manual_holds","overrides","pending_resumes","applied","deviations"):
                self.data[k].pop(ent,None)
            self.event(ent,"Raam open · schema gepauzeerd",now)
        if w.get("paused") and reading!="on" and (reading=="unknown" or elapsed>=120):
            self.event(ent,("Raam dicht" if reading=="off" else "Raamsensor onbekend")+" · schema hervat",now)
            w.clear()
            w.update(reading=reading,since=ts)
            self.data["applied"].pop(ent,None)
        return bool(w.get("paused"))

    def pause_heat(self,ent,state,now):
        w=self.data["windows"][ent]
        self.status[ent]="Raam open · pauze" if w["reading"]=="on" else "Raam dicht · wachttijd"
        if not state or state["state"] not in ("heat","auto"):return
        target=limits(state)[0]
        if self._resume_matches(state,target):
            w["confirmed"]=True
            w.pop("warned",None)
            return
        if w.get("confirmed") or w["attempts"]>=3:
            if not w.get("warned"):
                self.event(ent,"Raampauze · lage temperatuur niet bevestigd",now)
                w["warned"]=True
            self.status[ent]="Raampauze · controleer thermostaat"
            return
        if now.timestamp()<w.get("retry_at",0):return
        w.update(attempts=w["attempts"]+1,retry_at=now.timestamp()+15)
        self.event(ent,f"Raampauze · {target:g} °C aangevraagd",now)
        self.save()
        self.ha.set_temp(ent,target)

    def sync_zone_order(self):
        # Display order is separate from the scheduler, so reordering never changes setpoints.
        zones=self.data["zones"]
        order=self.data.get("zone_order",[])
        if not isinstance(order,list):
            order=[]
        result=[]
        for ent in order:
            if isinstance(ent,str) and ent in zones and ent not in result:
                result.append(ent)
        result.extend(ent for ent in zones if ent not in result)
        self.data["zone_order"]=result
    @contextmanager
    def _config_change(self):
        # A failed edit must not change the live scheduler or remove a timer.
        with self.lock:
            previous=deepcopy(self.data),self.status.copy()
            try:
                yield
            except Exception:
                self.data,self.status=previous
                raise
    def update_order(self,raw):
        with self._config_change():
            order=raw.get("order")
            if not isinstance(order,list) or any(not isinstance(ent,str) for ent in order):
                raise ValueError("Ongeldige zonevolgorde.")
            if len(order)!=len(self.data["zones"]) or set(order)!=set(self.data["zones"]):
                raise ValueError("De zones zijn gewijzigd. Sluit dit venster en probeer opnieuw.")
            if order!=self.data["zone_order"]:
                self.data["zone_order"]=list(order)
                self.save()
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(".tmp")
        with tmp.open("w") as f:
            json.dump(self.data,f,indent=2,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,self.path)
    def current(self):
        self.info=self.ha.config()
        if self.info.get("unit_system",{}).get("temperature")!="°C":
            raise ValueError("Deze versie ondersteunt Celsius.")
        now=dt.datetime.now(ZoneInfo(self.info["time_zone"]))
        return now
    def all_states(self):
        return {s["entity_id"]:s for s in self.ha.states() if isinstance(s,dict) and isinstance(s.get("entity_id"),str)}
    def read_states(self):
        return {ent:s for ent,s in self.all_states().items() if valid_climate(s)}
    def update_settings(self,raw):
        with self._config_change():
            settings=validate_settings(raw,self.all_states())
            old=self.data["mode"]["settings"].get("trip")
            if "expected_trip" in raw and raw["expected_trip"]!=old:
                raise ValueError("De vakantieplanning is intussen gewijzigd. Vernieuw de pagina.")
            if "trip" in raw and raw["trip"] is not None and raw["trip"]!=old:
                settings["trip"]=validate_trip(raw["trip"],self.current())
            elif old and raw.get("trip",old) is not None:
                settings["trip"]=old
            if settings.get("return_entity"):settings.pop("trip",None)
            if self.data["mode"]["settings"].get("dashboard") and not settings.get("dashboard"):
                self.data["dashboard_cleanup"]=True
            self.data["mode"]["settings"]=settings
            self.save()
    def update_zone(self,raw):
        with self._config_change():
            self.current()
            states=self.all_states()
            zone=validate_zone(raw,states.get(raw.get("entity"),{}))
            entity=zone["entity"]
            before=self.data["zones"].get(entity)
            sensor_links(raw,zone,before,states)
            if "expected_zone" in raw and raw["expected_zone"]!=before:
                raise ValueError("Deze zone is intussen gewijzigd. Je wijzigingen zijn niet opgeslagen. Noteer ze en herlaad de pagina.")
            if before!=zone:
                if before and (before.get("window")!=zone.get("window") or not zone["enabled"]):
                    self.data["windows"].pop(entity,None)
                self.samples.pop(entity,None)
                self.data["zones"][entity]=zone
                self.event(entity,"Zone opgeslagen" if zone["enabled"] else "Zone opgeslagen · schema uit")
                self.sync_zone_order()
                # A changed plan is explicit consent to resync. Name-only edit is not.
                active=self.data["mode"]["active"]
                if before is None or before["enabled"]!=zone["enabled"] or before["profiles"][active]!=zone["profiles"][active]:
                    self.data["applied"].pop(entity,None)
                    self.data["overrides"].pop(entity,None)
                    self.data["manual_holds"].pop(entity,None)
                    self.data["pending_resumes"].pop(entity,None)
                self.save()
            return deepcopy(zone)
    def delete_zone(self,entity):
        with self._config_change():
            for k in ("zones","applied","overrides","manual_holds","pending_resumes","windows","deviations"):
                self.data[k].pop(entity,None)
            self.data["heat_rates"].pop(entity,None)
            self.samples.pop(entity,None)
            self.status.pop(entity,None)
            self.sync_zone_order()
            self.save()
    def _confirm_resume(self,ent,key):
        self.event(ent,"Tijdelijke instelling bevestigd" if key.startswith("override:") else "Schema hervat · bevestigd")
        self.data["applied"][ent]=key
        self.data["pending_resumes"].pop(ent,None)
        self.status[ent]="Tijdelijk actief" if key.startswith("override:") else "Schema actief"
    @staticmethod
    def _resume_matches(state,target):
        actual=state.get("attributes",{}).get("temperature") if state else None
        return bool(state and state.get("state") in ("heat","auto") and
                    isinstance(actual,(int,float)) and abs(actual-target)<=1e-5)
    def _process_resume(self,ent,state,now,verify_immediately=False):
        """Wait for actual HA state; retry a bounded number of writes, never claim success early."""
        pending=self.data["pending_resumes"][ent]
        target,key=pending["target"],pending["key"]
        action="Tijdelijk instellen" if pending.get("kind")=="temporary" else "Hervatten"
        # Temporary requests explicitly reassert the chosen temperature, even if HA
        # reports it already. Verify again on the next polling cycle: some integrations
        # optimistically echo a new setpoint before the device has accepted it.
        temporary=pending.get("kind")=="temporary"
        first_temporary=temporary and pending["attempts"]==0
        settling=temporary and pending["attempts"]>0 and now.timestamp()<pending["retry_at"]
        if not first_temporary and not settling and self._resume_matches(state,target):
            self._confirm_resume(ent,key)
            return True
        if pending.get("failed"):
            self.status[ent]=action+" niet bevestigd"
            return False
        self.status[ent]=action+" bezig"
        if now.timestamp()<pending["retry_at"]:
            return False
        if pending["attempts"]>=RESUME_MAX_ATTEMPTS:
            pending["failed"]=True
            self.event(ent,action+" niet bevestigd",now)
            self.status[ent]=action+" niet bevestigd"
            LOG.warning("%s %s: setpoint %s °C niet bevestigd",action,ent,target)
            return True
        pending["attempts"]+=1
        pending["retry_at"]=now.timestamp()+RESUME_RETRY_SECONDS
        self.event(ent,f"{action} · {target:g} °C aangevraagd",now)
        # Persist the attempt before sending so a restart never loses the retry limit.
        self.save()
        try:
            self.ha.set_temp(ent,target)
            LOG.info("%s %s: setpoint %s °C aangevraagd (poging %s)",action,ent,target,pending["attempts"])
            if verify_immediately:
                current=self.read_states().get(ent)
                if not temporary and self._resume_matches(current,target):
                    self._confirm_resume(ent,key)
        except Exception as e:
            LOG.warning("%s %s: %s",action,ent,type(e).__name__)
        return True
    def resume_zone(self,ent):
        """Explicit resume only affects the requested thermostat, using the active helper program."""
        with self.lock:
            z=self.data["zones"].get(ent)
            if not z or not z["enabled"]:
                raise ValueError("Activeer eerst het weekprogramma.")
            if self.data["windows"].get(ent,{}).get("paused"):
                raise ValueError("Wacht tot de raampauze voorbij is.")
            now=self.current()
            all_states=self.all_states()
            state=all_states.get(ent)
            if not state or not valid_climate(state) or state.get("state") not in ("heat","auto"):
                raise ValueError("Thermostaat uit of niet beschikbaar. Hervatten is nog niet uitgevoerd.")
            mode,_=program(self.data["mode"]["settings"],all_states,self.data["mode"]["active"],now)
            key,target,_=effective_segment(z,now,mode,self.data["applied"].get(ent),resolved_trip(self.data["mode"]["settings"],all_states,now))
            temp(target,*limits(state))
            self.data["overrides"].pop(ent,None)
            self.data["applied"].pop(ent,None)
            self.data["manual_holds"].pop(ent,None)
            self.data["pending_resumes"][ent]={"key":key,"target":target,"attempts":0,
                                                "retry_at":now.timestamp(),"failed":False}
            self._process_resume(ent,state,now,verify_immediately=True)
            self.save()
            return {"resume_state":"pending" if ent in self.data["pending_resumes"] else "confirmed"}
    def override(self,raw):
        with self.lock:
            ent=raw.get("entity")
            z=self.data["zones"].get(ent)
            if not z or not z["enabled"]:
                raise ValueError("Activeer eerst het weekprogramma.")
            if raw.get("clear") is True:
                return self.resume_zone(ent)
            if self.data["windows"].get(ent,{}).get("paused"):
                raise ValueError("Wacht tot de raampauze voorbij is.")
            now=self.current()
            all_states=self.all_states()
            state=all_states.get(ent)
            if not state or not valid_climate(state) or state.get("state") not in ("heat","auto"):
                raise ValueError("Thermostaat uit of niet beschikbaar. Tijdelijk instellen is nog niet uitgevoerd.")
            minutes=raw.get("minutes")
            if type(minutes) is not int or not 15<=minutes<=720:
                raise ValueError("Kies 15 tot 720 minuten.")
            target=temp(raw.get("temp"),*limits(state))
            until=now.timestamp()+minutes*60
            mode,_=program(self.data["mode"]["settings"],all_states,self.data["mode"]["active"],now)
            self.data["overrides"][ent]={"temp":target,"until":until,"profile":mode}
            self.data["applied"].pop(ent,None)
            self.data["manual_holds"].pop(ent,None)
            self.data["pending_resumes"][ent]={"kind":"temporary","key":f"override:{until}","target":target,
                                                "attempts":0,"retry_at":now.timestamp(),"failed":False}
            self._process_resume(ent,state,now,verify_immediately=True)
            self.save()
            return {"temporary_state":"pending" if ent in self.data["pending_resumes"] else "confirmed",
                    "target":target,"until":until}
    def learn_heat(self,ent,now,current,target):
        """One bounded observation per continuous demand, held in memory only."""
        ts=now.timestamp()
        prev=self.samples.get(ent)
        if not prev or prev["target"]!=target or not 0<=ts-prev["last"]<=180:
            self.samples[ent]={"target":target,"start":ts,"last":ts,"initial":current}
            return False
        prev["last"]=ts
        minutes=(ts-prev["start"])/60
        rise=current-prev["initial"]
        if prev.get("done") or minutes>180 or current<prev["initial"]-.3:
            prev["done"]=True
            return False
        if current<target-.1 and minutes<60:
            return False
        prev["done"]=True
        if minutes<5 or rise<.4 or target-prev["initial"]<.4:
            return False
        observed=max(5,min(120,minutes/rise))
        rates=self.data["heat_rates"]
        rates[ent]=round(.7*rates.get(ent,30)+.3*observed,2)
        return True

    def tick(self,now=None):
        with self.lock:
            if not any(z["enabled"] for z in self.data["zones"].values()):
                return
            now=now or self.current()
            all_states=self.all_states()
            states={e:s for e,s in all_states.items() if valid_climate(s)}
            mode,warning=program(self.data["mode"]["settings"],all_states,self.data["mode"]["active"],now)
            changed=False
            previous_event=self.data["events"][:1]
            old_windows=deepcopy(self.data["windows"])
            if mode!=self.data["mode"]["active"]:
                self.samples.clear()
                self.data["mode"]["active"]=mode
                self.event(None,"Programma · "+{"home":"Thuis","away":"Afwezig","vacation":"Vakantie"}[mode],now)
                # A switch of program is an explicit new schedule boundary.
                # A temporary request already made for this newly resolved mode survives:
                # the helper may have switched just before the scheduler noticed it.
                keep={ent:o for ent,o in self.data["overrides"].items()
                      if o.get("profile")==mode and o["until"]>now.timestamp()}
                self.data["overrides"]=keep
                self.data["manual_holds"].clear()
                self.data["applied"]={ent:key for ent,key in self.data["applied"].items()
                                      if ent in keep and key==f'override:{keep[ent]["until"]}'}
                changed=True
                LOG.info("Actief verwarmingsprogramma: %s",mode)
            for ent,z in self.data["zones"].items():
                if not z["enabled"]:
                    self.status[ent]="Gepauzeerd"
                    continue
                try:
                    if self.window_tick(ent,z,all_states,now):
                        self.samples.pop(ent,None)
                        self.pause_heat(ent,states.get(ent),now)
                        continue
                    key,target,next_boundary=segment(z,now,mode)
                    override=self.data["overrides"].get(ent)
                    if override:
                        if override["until"]>now.timestamp():
                            key,target=f'override:{override["until"]}',override["temp"]
                        else:
                            self.data["overrides"].pop(ent,None)
                            self.event(ent,"Tijdelijke instelling afgelopen",now)
                            override=None
                            changed=True
                    elif (self.data["applied"].get(ent)!=key
                          and self.data["applied"].get(ent)==legacy_segment_key(z,now,mode)):
                        # Preserve a previously applied setpoint (and any manual deviation)
                        # when moving from daily keys to true weekly interval keys.
                        self.data["applied"][ent]=key
                        changed=True
                    s=states.get(ent)
                    if not s:
                        self.samples.pop(ent,None)
                        self.status[ent]="Niet beschikbaar"
                        continue
                    if s["state"] not in ("heat","auto"):
                        self.samples.pop(ent,None)
                        self.status[ent]="Thermostaat uit / andere modus — niet aangepast"
                        continue
                    pending=self.data["pending_resumes"].get(ent)
                    applied=self.data["applied"].get(ent)
                    current=measured(s)
                    actual=s["attributes"]["temperature"]
                    clear=not z.get("window") or self.data["windows"][ent]["reading"]=="off"
                    eligible=z.get("preheat") and mode=="home" and not override and clear and not warning and current is not None
                    early=None if override else early_block(z,now,mode,(key,target,next_boundary))
                    if early:
                        # Keep a started run stable as the measured temperature rises.
                        started=applied==early[0] or (pending and pending["key"]==early[0])
                        if started or (eligible and not pending and applied==key and abs(actual-target)<1e-5
                              and early[2].timestamp()-now.timestamp()<=60*(early[1]-current)*self.data["heat_rates"].get(ent,30)):
                            key,target,next_boundary=early
                    returning=return_block(z,now,mode,resolved_trip(self.data["mode"]["settings"],all_states,now))
                    if returning and not override:
                        started=applied==returning[0] or (pending and pending["key"]==returning[0])
                        if started or (not pending and clear and current is not None
                            and returning[1]>target and returning[1]>current
                            and (applied!=key or abs(actual-target)<1e-5)
                            and returning[2].timestamp()-now.timestamp()<=60*(returning[1]-current)*self.data["heat_rates"].get(ent,30)):
                            key,target,next_boundary=returning
                    heating=key.startswith(("early:","return:"))
                    temp(target,*limits(s))
                    if pending:
                        if pending["key"]==key:
                            if self._process_resume(ent,s,now): changed=True
                            continue
                        # A real schedule boundary or program switch supersedes a stale request.
                        self.data["pending_resumes"].pop(ent,None)
                        changed=True
                    if eligible and abs(actual-target)<1e-5 and (heating or target>profile_for(z,mode)["base"]):
                        if self.learn_heat(ent,now,current,target):changed=True
                    else:self.samples.pop(ent,None)
                    deviations=self.data["deviations"]
                    if self.data["applied"].get(ent)==key and abs(actual-target)>1e-5:
                        if deviations.get(ent)!=actual:
                            deviations[ent]=actual
                            self.event(ent,f"Afwijking gedetecteerd · {actual:g} °C",now)
                    elif deviations.pop(ent,None) is not None:changed=True
                    holds=self.data["manual_holds"]
                    hold=holds.get(ent)
                    if self.data["applied"].get(ent)==key:
                        # With a real next block (or an explicit app override), the
                        # interval identity already determines when the planner resumes.
                        if override or next_boundary is not None or abs(actual-target)<=1e-5:
                            if holds.pop(ent,None) is not None: changed=True
                            self.status[ent]="Tijdelijk actief" if override else "Voorverwarmen" if heating and abs(actual-target)<1e-5 else "Schema actief"
                            continue
                        # Constant program: a dashboard/HomeKit deviation gets a durable
                        # fallback timer. Each newly detected target starts that timer anew.
                        if hold and hold.get("key")==key and hold["until"]<=now.timestamp():
                            holds.pop(ent,None)
                            self.data["applied"].pop(ent,None)
                            changed=True
                            # Fall through to reapply; failures retry rather than starting a new timer.
                        else:
                            if (not hold or hold.get("key")!=key or abs(hold["temp"]-actual)>1e-5):
                                minutes=self.data["mode"]["settings"]["manual_hold_minutes"]
                                holds[ent]={"key":key,"temp":actual,"until":now.timestamp()+minutes*60}
                                changed=True
                            self.status[ent]="Schema actief"
                            continue
                    elif holds.pop(ent,None) is not None:
                        changed=True
                    if abs(s["attributes"]["temperature"]-target)>1e-5:
                        self.ha.set_temp(ent,target)
                        self.event(ent,("Voorverwarmen" if heating else "Schema")+f" · {target:g} °C aangevraagd",now)
                        LOG.info("Setpoint %s: %s °C",ent,target)
                    self.data["applied"][ent]=key
                    changed=True
                    self.status[ent]="Tijdelijk actief" if override else "Voorverwarmen" if heating and abs(actual-target)<1e-5 else "Schema actief"
                except Exception as e:
                    if not self.status.get(ent,"").startswith("Setpoint niet toegepast"):
                        self.event(ent,"Instellen mislukt · controleer thermostaat",now)
                    self.status[ent]="Setpoint niet toegepast; volgende poging automatisch."
                    LOG.warning("%s: %s",ent,type(e).__name__)
            if changed or previous_event!=self.data["events"][:1] or old_windows!=self.data["windows"]:
                self.save()
    def snapshot(self):
        with self.lock:
            err=None
            try:
                now=self.current()
                all_states=self.all_states()
                states={e:s for e,s in all_states.items() if valid_climate(s)}
            except Exception:
                err="Home Assistant niet bereikbaar of geen ondersteunde Celsius-configuratie."
                now=None
                states={}
                all_states={}
            entities=[]
            for e,s in sorted(states.items()):
                a=s["attributes"]
                lo,hi,step=limits(s)
                entities.append({"entity":e,"name":a.get("friendly_name",e),"current":a.get("current_temperature"),
                    "target":a.get("temperature"),"min":lo,"max":hi,"step":step,"mode":s["state"]})
            settings=self.data["mode"]["settings"]
            active=self.data["mode"]["active"]
            trip=resolved_trip(settings,all_states,now)
            resolved,warning=program(settings,all_states,active,now)
            # If none of the zones is enabled, show resolved mode without sending commands.
            if not any(z["enabled"] for z in self.data["zones"].values()): active=resolved
            helpers=[{"entity":ent,"name":s.get("attributes",{}).get("friendly_name",ent),
                      "state":s.get("state"),"options":s.get("attributes",{}).get("options",[])}
                     for ent,s in sorted(all_states.items()) if HELPER.fullmatch(ent)]
            plans = {
                ent: plan_view(zone, states.get(ent), now, self.data["applied"].get(ent),
                               self.data["overrides"].get(ent),active,self.data["manual_holds"].get(ent),self.data["pending_resumes"].get(ent),trip)
                for ent, zone in self.data["zones"].items() if now and zone["enabled"]
            }
            sensors=[{"entity":ent,"name":s.get("attributes",{}).get("friendly_name",ent),"kind":kind,
                      "device_class":s.get("attributes",{}).get("device_class")}
                     for ent,s in sorted(all_states.items()) if (kind:=sensor_kind(ent,s))]
            batteries={e:battery_view(z,all_states) for e,z in self.data["zones"].items()}
            windows=deepcopy(self.data["windows"])
            for e,w in windows.items():
                if e in plans and w.get("paused"):plans[e]["available"]=False
            return {"heat_rates":deepcopy(self.data["heat_rates"]),"events":deepcopy(self.data["events"]),"windows":windows,"sensors":sensors,"batteries":batteries,
                "time":now.isoformat() if now else None,"timezone":self.info.get("time_zone"),
                "entities":entities,"zones":[deepcopy(self.data["zones"][ent]) for ent in self.data["zone_order"]],"overrides":deepcopy(self.data["overrides"]),
                "status":deepcopy(self.status),"plans":plans,"mode":{"active":active,"resolved":resolved,"trip":trip,"warning":warning,"settings":deepcopy(settings)},"helpers":helpers,"error":err}

def server(planner,demo=False):
    nonce=secrets.token_urlsafe(32)
    script=(WEB/"app.js").read_text()
    style=(WEB/"style.css").read_text()
    script_hash=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,fmt,*args):
            pass
        def respond(self,status,body,mime="application/json"):
            if not isinstance(body,bytes):
                body=json.dumps(body,allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy",f"default-src 'self'; script-src 'self' 'sha256-{script_hash}'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; object-src 'none'")
            self.end_headers()
            self.wfile.write(body)
        def allowed(self):
            if self.client_address[0]!=("127.0.0.1" if demo else "172.30.32.2"):
                self.respond(403,{"error":"Alleen via Home Assistant Ingress."})
                return False
            return True
        def do_GET(self):
            if not self.allowed(): return
            path=self.path.split("?")[0]
            if path in ("/","/index.html"):
                prefix=self.headers.get("X-Forwarded-Prefix") or self.headers.get("X-Ingress-Path") or ""
                if not re.fullmatch(r"/api/hassio_ingress/[A-Za-z0-9_\-]+/?",prefix):
                    prefix=""
                page=(WEB/"index.html").read_text().replace("__CSRF__",nonce).replace("__PREFIX__",html.escape(prefix.rstrip("/"),quote=True))
                page=page.replace('<link rel="stylesheet" href="style.css">',"<style>"+style+"</style>")
                page=page.replace('<script defer src="app.js"></script>', "")
                page=page.replace('</body>',"<script>"+script+"</script></body>")
                LOG.info("Webinterface geopend via %s", "Ingress" if prefix else "direct")
                self.respond(200,page.encode(),"text/html; charset=utf-8")
            elif path=="/app.js":
                self.respond(200,(WEB/"app.js").read_bytes(),"text/javascript; charset=utf-8")
            elif path=="/style.css":
                self.respond(200,(WEB/"style.css").read_bytes(),"text/css; charset=utf-8")
            elif path=="/api/state":
                self.respond(200,planner.snapshot()|{"demo":demo})
            else:
                self.respond(404,{"error":"Niet gevonden."})
        def do_POST(self):
            if not self.allowed(): return
            try:
                if self.headers.get("X-Planner-CSRF")!=nonce or self.headers.get("Content-Type")!="application/json":
                    self.respond(403,{"error":"Ververs de pagina."})
                    return
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=250000: raise ValueError("Ongeldige aanvraaggrootte.")
                raw=json.loads(self.rfile.read(size))
                if not isinstance(raw,dict): raise ValueError("Ongeldige aanvraag.")
                result={}
                if self.path=="/api/zone": result={"zone":planner.update_zone(raw)}
                elif self.path=="/api/delete":
                    if not isinstance(raw.get("entity"),str) or not ENTITY.fullmatch(raw["entity"]): raise ValueError("Ongeldige zone.")
                    planner.delete_zone(raw["entity"])
                elif self.path=="/api/override": result=planner.override(raw) or {}
                elif self.path=="/api/settings": planner.update_settings(raw)
                elif self.path=="/api/order": planner.update_order(raw)
                else:
                    self.respond(404,{"error":"Niet gevonden."});return
                self.respond(200,{"ok":True}|result)
            except (ValueError,TypeError,KeyError) as e:
                self.respond(400,{"error":str(e)})
            except Exception as e:
                LOG.warning("Request: %s",type(e).__name__)
                self.respond(503,{"error":"Opslaan mislukt. Controleer Home Assistant en de app-log."})
    def dashboard_loop():
        while True:
            try:
                with planner.lock:
                    enabled=planner.data["mode"]["settings"].get("dashboard")
                    cleanup=planner.data.get("dashboard_cleanup")
                if enabled or cleanup:
                    view=planner.snapshot() if enabled else None
                    if not view or (not view["error"] and view["mode"]["settings"].get("dashboard")):
                        planner.ha.publish(dashboard_states(view) if enabled else {})
                        if cleanup:
                            with planner.lock:
                                planner.data.pop("dashboard_cleanup",None)
                                planner.save()
            except Exception as e:
                LOG.warning("Dashboard niet bijgewerkt: %s",type(e).__name__)
            time.sleep(30)
    if not demo:threading.Thread(target=dashboard_loop,daemon=True).start()
    def loop():
        while True:
            try: planner.tick()
            except Exception as e: LOG.warning("Planner niet beschikbaar: %s",type(e).__name__)
            time.sleep(15)
    threading.Thread(target=loop,daemon=True).start()
    srv=ThreadingHTTPServer(("127.0.0.1" if demo else "0.0.0.0",8099),Handler)
    LOG.info("Heating Planner gestart (%s)", "demo" if demo else "ingress")
    srv.serve_forever()

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    demo="--demo" in sys.argv
    server(Planner(DemoHA() if demo else HomeAssistant(), "demo-schedules.json" if demo else "/data/schedules.json"),demo)
