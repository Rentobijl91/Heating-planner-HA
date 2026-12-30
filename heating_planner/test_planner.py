import datetime as dt
import json
from copy import deepcopy
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo
from planner import Planner, DemoHA, validate_zone, segment, plan_view, selected_mode, DEFAULT_SETTINGS

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"schedule.json"
        self.ha=DemoHA()
        self.p=Planner(self.ha,self.path)
        self.z={"entity":"climate.badkamer","name":"Badkamer","enabled":True,"base":19,"days":[[{"start":360,"end":540,"temp":22},{"start":1080,"end":1260,"temp":22}] for _ in range(7)]}
    def tearDown(self):
        self.tmp.cleanup()
    def now(self,h,m=0):
        return dt.datetime(2026,12,29,h,m,tzinfo=ZoneInfo("Europe/Amsterdam"))
    def test_edges(self):
        for h,m,t in [(5,59,19),(6,0,22),(8,59,22),(9,0,19),(18,0,22),(21,0,19)]:
            self.assertEqual(segment(self.z,self.now(h,m))[1],t)
    def test_only_one_call_and_restart(self):
        self.p.update_zone(self.z)
        self.p.tick(self.now(6))
        self.p.tick(self.now(7))
        self.assertEqual(self.ha.calls,[("climate.badkamer",22)])
        p=Planner(self.ha,self.path)
        p.tick(self.now(8))
        self.assertEqual(len(self.ha.calls),1)
        p.tick(self.now(10))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",19))
    def test_pause_no_calls(self):
        self.z["enabled"]=False
        self.p.update_zone(self.z)
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls,[])
    def test_no_hvac_switch(self):
        self.p.update_zone(self.z)
        self.ha.items[0]["state"]="off"
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls,[])
        self.ha.items[0]["state"]="heat"
        self.p.tick(self.now(7))
        self.assertEqual(len(self.ha.calls),1)
    def test_override_expiry(self):
        self.p.update_zone(self.z)
        self.p.data["overrides"]["climate.badkamer"]={"temp":23,"until":self.now(7).timestamp()}
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",23))
        self.p.tick(self.now(7))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",22))
    def test_reject_overlap(self):
        self.z["days"][0].append({"start":500,"end":600,"temp":22})
        with self.assertRaises(ValueError): self.p.update_zone(self.z)
    def test_reject_wrong_entity(self):
        self.z["entity"]="switch.test"
        with self.assertRaises(ValueError): self.p.update_zone(self.z)
    def test_reject_invalid_temperature(self):
        self.z["days"][0][0]["temp"]=40
        with self.assertRaises(ValueError): self.p.update_zone(self.z)
    def test_manual_same_time_block(self):
        self.p.update_zone(self.z);self.p.tick(self.now(6))
        self.ha.items[0]["attributes"]["temperature"]=20
        self.p.tick(self.now(7))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],20)
    def test_deleted_zone(self):
        self.p.update_zone(self.z);self.p.delete_zone(self.z["entity"]);self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls,[])
    def test_detect_manual_override_without_reapplying(self):
        self.p.update_zone(self.z)
        self.p.tick(self.now(6))
        self.ha.items[0]["attributes"]["temperature"]=23
        view=plan_view(self.z,self.ha.items[0],self.now(7),self.p.data["applied"]["climate.badkamer"],None)
        self.assertTrue(view["deviating"])
        self.assertEqual(view["scheduled"],22)
        self.assertEqual(view["actual"],23)
        self.assertIn("T09:00",view["next_boundary"])
        self.p.tick(self.now(7))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],23)
    def test_resume_manual_override(self):
        self.p.update_zone(self.z);self.p.tick(self.now(6))
        self.ha.items[0]["attributes"]["temperature"]=23
        self.p.current=lambda:self.now(7)
        self.p.override({"entity":"climate.badkamer","clear":True})
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",22))
        self.p.tick(self.now(7))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",22))
    def test_no_false_manual_detection_pending(self):
        self.p.update_zone(self.z)
        view=plan_view(self.z,self.ha.items[0],self.now(6),None,None)
        self.assertFalse(view["deviating"])
    def test_timed_override_view(self):
        self.p.update_zone(self.z)
        o={"temp":23,"until":self.now(8).timestamp()}
        self.p.data["overrides"]["climate.badkamer"]=o
        self.p.tick(self.now(6))
        view=plan_view(self.z,self.ha.items[0],self.now(7),self.p.data["applied"]["climate.badkamer"],o)
        self.assertFalse(view["deviating"])
        self.assertEqual(view["expected"],23)
        self.assertEqual(view["override_until"],o["until"])
    def zone_with_profiles(self):
        z={k:v for k,v in self.z.items() if k not in ("base","days")}
        z["profiles"]={
            "home":{"base":19,"days":deepcopy(self.z["days"])},
            "away":{"base":16,"days":[[] for _ in range(7)]},
            "vacation":{"base":14,"days":[[] for _ in range(7)]}}
        return z
    def test_migration_from_v02(self):
        self.path.write_text(json.dumps({"zones":{"climate.badkamer":self.z},"applied":{"climate.badkamer":segment(self.z,self.now(6))[0]},"overrides":{}}))
        p=Planner(self.ha,self.path)
        profiles=p.data["zones"]["climate.badkamer"]["profiles"]
        self.assertEqual(profiles["home"],profiles["away"])
        self.assertEqual(profiles["home"],profiles["vacation"])
        profiles["away"]["base"]=17
        self.assertEqual(profiles["home"]["base"],19)
        p.tick(self.now(6))
        self.assertEqual(self.ha.calls,[]) # preserves prior applied key
    def test_manual_profile_switch(self):
        self.p.update_zone(self.zone_with_profiles())
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",22))
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",16))
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"vacation"})
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",14))
        self.p.update_settings(DEFAULT_SETTINGS)
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],("climate.badkamer",22))
    def test_helper_priorities(self):
        settings=DEFAULT_SETTINGS|{"status_entity":"input_select.demo_status","vacation_entity":"input_boolean.demo_vacation","vacation_value":"Vakantie"}
        self.p.update_zone(self.zone_with_profiles());self.p.update_settings(settings)
        self.p.tick(self.now(6));self.assertEqual(self.ha.calls[-1][1],22)
        self.ha.items[2]["state"]="Afwezig"
        self.p.tick(self.now(7));self.assertEqual(self.ha.calls[-1][1],16)
        self.ha.items[3]["state"]="on"
        self.p.tick(self.now(7));self.assertEqual(self.ha.calls[-1][1],14)
        self.ha.items[3]["state"]="unavailable";self.ha.items[2]["state"]="Thuis"
        self.p.tick(self.now(7));self.assertEqual(self.ha.calls[-1][1],14)
        self.ha.items[3]["state"]="off";self.ha.items[2]["state"]="Slapen"
        self.p.tick(self.now(7));self.assertEqual(self.ha.calls[-1][1],22)
    def test_edit_inactive_profile_keeps_override(self):
        z=self.zone_with_profiles();self.p.update_zone(z)
        o={"temp":23,"until":self.now(8).timestamp()}
        self.p.data["overrides"]["climate.badkamer"]=o
        self.p.tick(self.now(6))
        z["profiles"]["away"]["base"]=17;self.p.update_zone(z)
        self.assertEqual(self.p.data["overrides"]["climate.badkamer"],o)
        self.p.tick(self.now(7));self.assertEqual(self.ha.calls[-1][1],23)
    def test_switch_cancels_override(self):
        self.p.update_zone(self.zone_with_profiles())
        self.p.data["overrides"]["climate.badkamer"]={"temp":23,"until":self.now(8).timestamp()}
        self.p.tick(self.now(6))
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"});self.p.tick(self.now(7))
        self.assertEqual(self.ha.calls[-1][1],16)
        self.assertNotIn("climate.badkamer",self.p.data["overrides"])
    def test_mode_persists_restart(self):
        self.p.update_zone(self.zone_with_profiles())
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"vacation"})
        self.p.tick(self.now(6))
        p=Planner(self.ha,self.path);p.tick(self.now(7))
        self.assertEqual(p.data["mode"]["active"],"vacation")
        self.assertEqual(self.ha.calls,[("climate.badkamer",14)])
    def test_name_change_keeps_applied_and_override(self):
        z=self.zone_with_profiles()
        self.p.update_zone(z)
        ent=z["entity"]
        override={"temp":23,"until":self.now(8).timestamp()}
        self.p.data["overrides"][ent]=override
        self.p.tick(self.now(6))
        applied=deepcopy(self.p.data["applied"])
        before=deepcopy(self.p.data["zones"][ent]["profiles"])
        z["name"]="Badkamer beneden"
        z["name_mode"]="custom"
        self.p.update_zone(z)
        self.assertEqual(self.p.data["applied"],applied)
        self.assertEqual(self.p.data["overrides"][ent],override)
        self.assertEqual(self.p.data["zones"][ent]["profiles"],before)
        self.assertEqual(self.p.data["zones"][ent]["name_mode"],"custom")
        p=Planner(self.ha,self.path)
        self.assertEqual(p.data["zones"][ent]["name"],"Badkamer beneden")
        self.assertEqual(p.data["zones"][ent]["name_mode"],"custom")
        p.tick(self.now(7))
        self.assertEqual(self.ha.calls,[(ent,23)])
    def test_name_mode_auto_and_invalid(self):
        z=self.zone_with_profiles()
        z["name_mode"]="auto"
        self.p.update_zone(z)
        self.assertEqual(self.p.snapshot()["zones"][0]["name_mode"],"auto")
        z["name_mode"]="other"
        with self.assertRaises(ValueError):
            self.p.update_zone(z)
    def test_half_degree_with_whole_degree_metadata(self):
        ent=self.z["entity"]
        self.ha.items[0]["attributes"]["target_temp_step"]=1
        z=self.zone_with_profiles()
        z["profiles"]["home"]["base"]=17.5
        z["profiles"]["home"]["days"][self.now(6).weekday()][0]["temp"]=21.5
        z["profiles"]["away"]["base"]=16.5
        z["profiles"]["vacation"]["base"]=14.5
        self.p.update_zone(z)
        self.p.tick(self.now(6))
        self.assertEqual(self.ha.calls[-1],(ent,21.5))
        self.p.tick(self.now(10))
        self.assertEqual(self.ha.calls[-1],(ent,17.5))
        self.p.override({"entity":ent,"temp":18.5,"minutes":30})
        self.assertEqual(self.p.data["overrides"][ent]["temp"],18.5)
        with self.assertRaises(ValueError):
            self.p.override({"entity":ent,"temp":30.5,"minutes":30})
        with self.assertRaises(ValueError):
            self.p.override({"entity":ent,"temp":18.25,"minutes":30})
    def test_preserve_finer_device_step(self):
        self.ha.items[0]["attributes"]["target_temp_step"]=.1
        self.z["base"]=17.3
        self.p.update_zone(self.z)
        self.assertEqual(self.p.snapshot()["zones"][0]["profiles"]["home"]["base"],17.3)
    def test_zone_order_preserves_schedule_and_persists(self):
        a=self.zone_with_profiles()
        b=deepcopy(a);b["entity"]="climate.woonkamer";b["name"]="Woonkamer"
        self.p.update_zone(a);self.p.update_zone(b)
        self.p.data["overrides"][a["entity"]]={"temp":23,"until":self.now(8).timestamp()}
        self.p.tick(self.now(6))
        before=deepcopy(self.p.data)
        order=[b["entity"],a["entity"]]
        self.p.update_order({"order":order})
        self.assertEqual(list(self.p.data["zones"]),[a["entity"],b["entity"]])
        self.assertEqual([z["entity"] for z in self.p.snapshot()["zones"]],order)
        for key in ("zones","applied","overrides","mode"):
            self.assertEqual(self.p.data[key],before[key])
        p=Planner(self.ha,self.path)
        self.assertEqual([z["entity"] for z in p.snapshot()["zones"]],order)
        calls=deepcopy(self.ha.calls)
        p.tick(self.now(7));self.assertEqual(self.ha.calls,calls)
        p.delete_zone(b["entity"])
        self.assertEqual(p.data["zone_order"],[a["entity"]])
        p.update_zone(b)
        self.assertEqual(p.data["zone_order"],[a["entity"],b["entity"]])
    def test_order_migration_and_invalid_lists(self):
        a=self.zone_with_profiles()
        b=deepcopy(a);b["entity"]="climate.woonkamer";b["name"]="Woonkamer"
        self.p.update_zone(a);self.p.update_zone(b)
        order=[a["entity"],b["entity"]]
        legacy=deepcopy(self.p.data);legacy.pop("zone_order")
        self.path.write_text(json.dumps(legacy))
        p=Planner(self.ha,self.path)
        self.assertEqual(p.data["zone_order"],order)
        for bad in ([a["entity"]],[a["entity"],a["entity"]],[a["entity"],"climate.unknown"],None,[a["entity"],{}]):
            with self.assertRaises(ValueError):
                p.update_order({"order":bad})
        self.assertEqual(p.data["zone_order"],order)
    def test_next_real_boundary_across_midnight(self):
        ent=self.z["entity"]
        self.p.update_zone(self.z)
        self.p.tick(self.now(22))
        self.ha.items[0]["attributes"]["temperature"]=23
        key,target,end=segment(self.z,self.now(23,30))
        self.assertEqual(end,self.now(6)+dt.timedelta(days=1))
        midnight=self.now(0)+dt.timedelta(days=1)
        self.p.tick(midnight)
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],23)
        self.assertEqual(segment(self.z,midnight)[0],key)
        self.assertEqual(self.p.data["manual_holds"],{})
        self.p.tick(end)
        self.assertEqual(self.ha.calls[-1],(ent,22))

    def test_sparse_week_and_real_midnight_edge(self):
        z=deepcopy(self.z);z["days"]=[[] for _ in range(7)]
        z["days"][4]=[{"start":0,"end":120,"temp":21}]
        key,target,end=segment(z,self.now(14))
        self.assertEqual(end,self.now(0)+dt.timedelta(days=3))
        self.assertEqual(segment(z,end)[1],21)
        self.assertEqual(segment(z,end-dt.timedelta(minutes=1))[0],key)
        z["days"]=[[] for _ in range(7)]
        self.assertIsNone(segment(z,self.now(14))[2])
        self.assertEqual(segment(z,self.now(14))[0],segment(z,self.now(14)+dt.timedelta(days=3))[0])

    def constant_zone(self,base=17):
        z=deepcopy(self.z);z["base"]=base;z["days"]=[[] for _ in range(7)]
        self.p.update_zone(z)
        return z

    def test_default_hold_persists_across_midnight_and_restart(self):
        z=self.constant_zone()
        self.p.update_settings(DEFAULT_SETTINGS|{"manual_hold_minutes":90})
        start=self.now(23,30);ent=z["entity"]
        self.p.tick(start)
        self.ha.items[0]["attributes"]["temperature"]=19
        self.p.tick(start)
        hold=deepcopy(self.p.data["manual_holds"][ent])
        deadline=start+dt.timedelta(minutes=90)
        self.assertEqual(hold["until"],deadline.timestamp())
        p=Planner(self.ha,self.path)
        self.assertEqual(p.data["mode"]["settings"]["manual_hold_minutes"],90)
        self.assertEqual(p.data["manual_holds"][ent],hold)
        p.tick(deadline-dt.timedelta(minutes=1))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],19)
        view=plan_view(z,self.ha.items[0],start,p.data["applied"][ent],None,"home",hold)
        self.assertTrue(view["deviating"])
        self.assertIsNone(view["next_boundary"])
        self.assertEqual(view["manual_until"],deadline.timestamp())
        p.tick(deadline)
        self.assertEqual(self.ha.calls[-1],(ent,17))
        self.assertNotIn(ent,p.data["manual_holds"])

    def test_new_external_target_restarts_fallback(self):
        z=self.constant_zone();ent=z["entity"]
        self.p.tick(self.now(14))
        self.ha.items[0]["attributes"]["temperature"]=19
        self.p.tick(self.now(14,1))
        old=deepcopy(self.p.data["manual_holds"][ent])
        self.p.update_settings(DEFAULT_SETTINGS|{"manual_hold_minutes":30})
        self.p.tick(self.now(14,15))
        self.assertEqual(self.p.data["manual_holds"][ent],old)
        self.ha.items[0]["attributes"]["temperature"]=20
        self.p.tick(self.now(14,20))
        self.assertEqual(self.p.data["manual_holds"][ent]["until"],self.now(14,50).timestamp())
        self.ha.items[0]["attributes"]["temperature"]=17
        self.p.tick(self.now(14,25))
        self.assertNotIn(ent,self.p.data["manual_holds"])

    def test_manual_resume_and_mode_change_cancel_hold(self):
        z=self.constant_zone();ent=z["entity"]
        self.p.tick(self.now(14))
        self.ha.items[0]["attributes"]["temperature"]=20
        self.p.tick(self.now(14,1))
        self.assertIn(ent,self.p.data["manual_holds"])
        self.p.current=lambda:self.now(14,2)
        self.p.override({"entity":ent,"clear":True})
        self.assertNotIn(ent,self.p.data["manual_holds"])
        self.p.tick(self.now(14,2))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],17)
        self.ha.items[0]["attributes"]["temperature"]=20
        self.p.tick(self.now(14,3))
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        self.p.tick(self.now(14,4))
        self.assertNotIn(ent,self.p.data["manual_holds"])
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],17)

    def test_fallback_expiry_retries_after_unavailable(self):
        z=self.constant_zone();ent=z["entity"]
        self.p.tick(self.now(14))
        self.ha.items[0]["attributes"]["temperature"]=20
        self.p.tick(self.now(14,1))
        self.ha.items[0]["state"]="off"
        self.p.tick(self.now(15,2))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],20)
        self.ha.items[0]["state"]="heat"
        self.p.tick(self.now(15,3))
        self.assertEqual(self.ha.calls[-1],(ent,17))

    def test_legacy_applied_constant_upgrade_does_not_override(self):
        z=deepcopy(self.z);z["base"]=17;z["days"]=[[] for _ in range(7)];ent=z["entity"]
        settings={k:v for k,v in DEFAULT_SETTINGS.items() if k!="manual_hold_minutes"}
        self.path.write_text(json.dumps({"zones":{ent:z},"applied":{ent:"2026-12-29:0:17"},"overrides":{},"mode":{"settings":settings,"active":"home"}}))
        p=Planner(self.ha,self.path)
        p.tick(self.now(14,33))
        self.assertEqual(self.ha.calls,[])
        self.assertEqual(p.data["applied"][ent],"constant:17")
        self.assertEqual(p.data["manual_holds"][ent]["until"],self.now(15,33).timestamp())

    def test_default_duration_validation(self):
        for bad in (0,14,16,721,True,"60"):
            with self.assertRaises(ValueError):
                self.p.update_settings(DEFAULT_SETTINGS|{"manual_hold_minutes":bad})

    def test_resume_immediately_confirmed_for_only_one_zone(self):
        z=self.constant_zone();ent=z["entity"]
        b=deepcopy(z);b["entity"]="climate.woonkamer";b["name"]="Woonkamer"
        self.p.update_zone(b)
        start=self.now(15,8)
        self.p.tick(start)
        self.ha.items[0]["attributes"]["temperature"]=17.5
        self.ha.items[1]["attributes"]["temperature"]=19.5
        self.p.tick(start)
        other_before=deepcopy(self.p.data["manual_holds"][b["entity"]])
        calls=len(self.ha.calls)
        self.p.current=lambda:start
        result=self.p.override({"entity":ent,"clear":True})
        self.assertEqual(result["resume_state"],"confirmed")
        self.assertEqual(self.ha.calls[calls:],[(ent,17)])
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],17)
        self.assertNotIn(ent,self.p.data["pending_resumes"])
        self.assertNotIn(ent,self.p.data["manual_holds"])
        self.assertEqual(self.p.data["manual_holds"][b["entity"]],other_before)
        self.assertEqual(self.p.snapshot()["plans"][ent]["actual"],17)

    def test_resume_without_confirmation_retries_and_persists(self):
        z=self.constant_zone();ent=z["entity"]
        start=self.now(15,8)
        self.p.tick(start)
        self.ha.items[0]["attributes"]["temperature"]=17.5
        self.p.tick(start)
        self.ha.set_temp=lambda entity,value:self.ha.calls.append((entity,value))
        self.p.current=lambda:start
        calls=len(self.ha.calls)
        result=self.p.override({"entity":ent,"clear":True})
        self.assertEqual(result["resume_state"],"pending")
        self.assertEqual(self.ha.calls[calls:],[(ent,17)])
        view=self.p.snapshot()["plans"][ent]
        self.assertEqual(view["resume_state"],"pending")
        self.assertEqual(view["actual"],17.5)
        self.assertFalse(view["applied"])
        self.assertFalse(view["deviating"])
        p=Planner(self.ha,self.path);p.current=lambda:start
        p.tick(start+dt.timedelta(seconds=10))
        self.assertEqual(len(self.ha.calls),calls+1)
        p.tick(start+dt.timedelta(seconds=15))
        self.assertEqual(len(self.ha.calls),calls+2)
        self.ha.items[0]["attributes"]["temperature"]=17
        p.tick(start+dt.timedelta(seconds=30))
        self.assertNotIn(ent,p.data["pending_resumes"])
        self.assertEqual(len(self.ha.calls),calls+2)
        self.assertEqual(p.data["applied"][ent],"constant:17")
        self.assertFalse(p.snapshot()["plans"][ent]["deviating"])

    def test_resume_failure_is_visible_and_retry_limit(self):
        z=self.constant_zone();ent=z["entity"]
        start=self.now(15)
        self.p.tick(start);self.ha.items[0]["attributes"]["temperature"]=17.5
        self.p.current=lambda:start
        self.ha.set_temp=lambda entity,value:self.ha.calls.append((entity,value))
        calls=len(self.ha.calls)
        self.p.override({"entity":ent,"clear":True})
        for delay in (15,30,45,60,75):
            self.p.tick(start+dt.timedelta(seconds=delay))
        self.assertEqual(self.ha.calls[calls:],[(ent,17)]*3)
        view=self.p.snapshot()["plans"][ent]
        self.assertEqual(view["resume_state"],"failed")
        self.assertFalse(view["applied"])
        self.assertEqual(view["actual"],17.5)
        self.assertNotIn(ent,self.p.data["manual_holds"])
        # A later manual retry is allowed and can succeed.
        self.ha.set_temp=DemoHA.set_temp.__get__(self.ha,DemoHA)
        self.assertEqual(self.p.override({"entity":ent,"clear":True})["resume_state"],"confirmed")
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],17)

    def test_resume_unavailable_keeps_existing_hold(self):
        z=self.constant_zone();ent=z["entity"]
        start=self.now(15)
        self.p.tick(start);self.ha.items[0]["attributes"]["temperature"]=19
        self.p.tick(start)
        hold=deepcopy(self.p.data["manual_holds"][ent])
        self.ha.items[0]["state"]="off"
        self.p.current=lambda:start
        with self.assertRaises(ValueError):
            self.p.override({"entity":ent,"clear":True})
        self.assertEqual(self.p.data["manual_holds"][ent],hold)
        self.assertNotIn(ent,self.p.data["pending_resumes"])

    def test_next_boundary_supersedes_stale_resume(self):
        ent=self.z["entity"]
        self.p.update_zone(self.z)
        start=self.now(8,59)
        self.p.tick(start)
        self.ha.items[0]["attributes"]["temperature"]=23
        self.p.current=lambda:start
        self.ha.set_temp=lambda entity,value:self.ha.calls.append((entity,value))
        self.p.override({"entity":ent,"clear":True})
        self.assertIn(ent,self.p.data["pending_resumes"])
        self.ha.set_temp=DemoHA.set_temp.__get__(self.ha,DemoHA)
        self.p.tick(self.now(9))
        self.assertNotIn(ent,self.p.data["pending_resumes"])
        self.assertEqual(self.ha.calls[-1],(ent,19))

    def test_temporary_away_immediate_and_expiry(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z)
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        start=self.now(17,5);self.p.current=lambda:start
        self.p.tick(start)
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],16)
        result=self.p.override({"entity":ent,"temp":18.5,"minutes":60})
        self.assertEqual(result["temporary_state"],"pending")
        self.assertEqual(result["until"],self.now(18,5).timestamp())
        self.assertEqual(self.ha.calls[-1],(ent,18.5))
        view=self.p.snapshot()["plans"][ent]
        self.assertEqual((view["actual"],view["expected"],view["scheduled"]),(18.5,18.5,16))
        self.assertEqual(view["temporary_state"],"pending")
        self.p.tick(start+dt.timedelta(seconds=15))
        self.assertIsNone(self.p.snapshot()["plans"][ent]["temporary_state"])
        calls=len(self.ha.calls)
        self.p.tick(self.now(18,4))
        self.assertEqual(len(self.ha.calls),calls)
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],18.5)
        self.p.tick(self.now(18,5))
        self.assertEqual(self.ha.calls[-1],(ent,16))
        self.assertNotIn(ent,self.p.data["overrides"])

    def test_temporary_reasserts_existing_value_and_retries_reversion(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z);self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        start=self.now(17,5);self.p.current=lambda:start
        self.p.tick(start)
        # HA reports the user's target, but the device may revert before next poll.
        self.ha.items[0]["attributes"]["temperature"]=18.5
        calls=len(self.ha.calls)
        self.p.override({"entity":ent,"temp":18.5,"minutes":60})
        self.assertEqual(self.ha.calls[calls:],[(ent,18.5)])
        self.ha.items[0]["attributes"]["temperature"]=16
        self.p.tick(start+dt.timedelta(seconds=15))
        self.assertEqual(self.ha.calls[calls:],[(ent,18.5),(ent,18.5)])
        self.p.tick(start+dt.timedelta(seconds=30))
        self.assertNotIn(ent,self.p.data["pending_resumes"])
        # Once confirmed, an intentional HomeKit change is still respected.
        self.ha.items[0]["attributes"]["temperature"]=19
        self.p.tick(start+dt.timedelta(seconds=45))
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],19)

    def test_temporary_during_helper_transition(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z)
        start=self.now(17,5);self.p.current=lambda:start
        self.p.tick(start)
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        self.p.override({"entity":ent,"temp":18.5,"minutes":60})
        self.assertEqual(self.p.data["overrides"][ent]["profile"],"away")
        self.p.tick(start+dt.timedelta(seconds=15))
        self.assertEqual(self.p.data["mode"]["active"],"away")
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],18.5)
        self.assertIn(ent,self.p.data["overrides"])
        self.assertNotIn(ent,self.p.data["pending_resumes"])
        # A subsequent real program switch still takes precedence.
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"vacation"})
        self.p.tick(start+dt.timedelta(seconds=30))
        self.assertNotIn(ent,self.p.data["overrides"])
        self.assertEqual(self.ha.items[0]["attributes"]["temperature"],14)

    def test_temporary_bounded_failure_and_resume(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z);self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        start=self.now(17,5);self.p.current=lambda:start
        self.p.tick(start)
        calls=len(self.ha.calls)
        self.ha.set_temp=lambda entity,value:self.ha.calls.append((entity,value))
        self.p.override({"entity":ent,"temp":18.5,"minutes":60})
        p=Planner(self.ha,self.path);p.current=lambda:start
        for sec in (15,30,45,60,75):
            p.tick(start+dt.timedelta(seconds=sec))
        self.assertEqual(self.ha.calls[calls:],[(ent,18.5)]*3)
        view=p.snapshot()["plans"][ent]
        self.assertEqual(view["temporary_state"],"failed")
        self.assertIsNone(view["resume_state"])
        self.assertEqual(view["actual"],16)
        self.assertEqual(view["expected"],18.5)
        self.assertEqual(p.override({"entity":ent,"clear":True})["resume_state"],"confirmed")
        self.assertNotIn(ent,p.data["overrides"])
        self.assertNotIn(ent,p.data["pending_resumes"])

    def test_temporary_expired_request_never_retried(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z);self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})
        start=self.now(17,5);self.p.current=lambda:start
        self.p.tick(start)
        self.ha.set_temp=lambda entity,value:self.ha.calls.append((entity,value))
        self.p.override({"entity":ent,"temp":18.5,"minutes":15})
        calls=len(self.ha.calls)
        self.p.tick(self.now(17,20))
        self.assertNotIn(ent,self.p.data["pending_resumes"])
        self.assertNotIn(ent,self.p.data["overrides"])
        self.assertEqual(len(self.ha.calls),calls)

    def test_temporary_unavailable_does_not_replace_timer(self):
        z=self.zone_with_profiles();ent=z["entity"]
        self.p.update_zone(z);self.p.current=lambda:self.now(17,5)
        self.p.override({"entity":ent,"temp":18.5,"minutes":60})
        before=deepcopy(self.p.data["overrides"][ent])
        self.ha.items[0]["state"]="off"
        with self.assertRaises(ValueError):
            self.p.override({"entity":ent,"temp":20,"minutes":30})
        self.assertEqual(self.p.data["overrides"][ent],before)

    def test_failed_config_write_restores_active_plan_and_timer(self):
        z=self.zone_with_profiles()
        self.p.update_zone(z)
        self.p.current=lambda:self.now(17)
        self.p.override({"entity":z["entity"],"temp":20,"minutes":45})
        before=deepcopy(self.p.data)
        def fail():
            raise OSError("disk full")
        self.p.save=fail
        z["profiles"]["home"]["base"]=20
        for action in (lambda:self.p.update_zone(z),lambda:self.p.delete_zone(z["entity"]),
                       lambda:self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away"})):
            with self.assertRaises(OSError): action()
            self.assertEqual(self.p.data,before)

    def test_stale_zone_cannot_overwrite_or_recreate(self):
        z=self.zone_with_profiles()
        first=self.p.update_zone(z|{"expected_zone":None})
        stale=deepcopy(first)
        z["profiles"]["away"]["base"]=15
        second=self.p.update_zone(z|{"expected_zone":first})
        self.assertEqual(second["profiles"]["away"]["base"],15)
        stale["profiles"]["home"]["base"]=21
        with self.assertRaisesRegex(ValueError,"intussen"):
            self.p.update_zone(stale|{"expected_zone":first})
        self.assertEqual(self.p.data["zones"][z["entity"]],second)
        self.p.delete_zone(z["entity"])
        with self.assertRaisesRegex(ValueError,"intussen"):
            self.p.update_zone(stale|{"expected_zone":first})
        self.assertFalse(self.p.data["zones"])

    def linked(self):
        z=self.zone_with_profiles()
        z.update(window="binary_sensor.raam",batteries=["sensor.knop","binary_sensor.knop"])
        self.contact={"entity_id":z["window"],"state":"off","attributes":{"device_class":"window"}}
        self.ha.items.extend([self.contact,
            {"entity_id":"sensor.knop","state":"18","attributes":{"device_class":"battery","unit_of_measurement":"%"}},
            {"entity_id":"binary_sensor.knop","state":"off","attributes":{"device_class":"battery"}}])
        self.p.update_zone(z)
        self.p.current=lambda:self.now(7)
        self.p.tick()
        return z["entity"]

    def test_window_delay_restart_close_and_new_schedule(self):
        e=self.linked()
        self.p.override({"entity":e,"temp":23,"minutes":180})
        self.contact["state"]="on"
        self.p.tick(self.now(7))
        self.p.tick(self.now(7)+dt.timedelta(seconds=29))
        self.assertEqual(self.ha.calls[-1],(e,23))
        self.p.tick(self.now(7)+dt.timedelta(seconds=30))
        self.assertEqual(self.ha.calls[-1],(e,5))
        self.assertNotIn(e,self.p.data["overrides"])
        p=Planner(self.ha,self.path)
        p.current=lambda:self.now(8)
        self.assertFalse(p.snapshot()["plans"][e]["available"])
        for request in ({"clear":True},{"temp":22,"minutes":60}):
            with self.assertRaises(ValueError):p.override({"entity":e,**request})
        self.contact["state"]="off"
        p.tick(self.now(8,59))
        p.tick(self.now(9))
        self.assertEqual(self.ha.calls[-1],(e,5))
        p.tick(self.now(9,1))
        self.assertEqual(self.ha.calls[-1],(e,19))
        self.assertFalse(p.data["windows"][e].get("paused"))

    def test_window_reopening_resets_close_delay(self):
        e=self.linked()
        for m,value in [(1,"on"),(2,"on"),(3,"off"),(4,"on"),(5,"off"),(6,"off")]:
            self.contact["state"]=value
            self.p.tick(self.now(7,m))
        self.assertEqual(self.ha.calls[-1],(e,5))
        self.p.tick(self.now(7,7))
        self.assertEqual(self.ha.calls[-1],(e,22))

    def test_window_unavailable_does_not_leave_minimum(self):
        e=self.linked()
        self.contact["state"]="on"
        self.p.tick(self.now(7,1));self.p.tick(self.now(7,2))
        self.contact["state"]="unavailable"
        self.p.tick(self.now(7,3))
        self.assertEqual(self.ha.calls[-1],(e,22))
        self.assertEqual(self.p.data["windows"][e]["reading"],"unknown")

    def test_window_short_opening_no_command(self):
        self.linked()
        before=list(self.ha.calls)
        self.contact["state"]="on";self.p.tick(self.now(7,1))
        self.contact["state"]="off";self.p.tick(self.now(7,1)+dt.timedelta(seconds=20))
        self.assertEqual(self.ha.calls,before)

    def test_window_off_thermostat_is_never_switched_on(self):
        self.linked()
        before=list(self.ha.calls)
        self.ha.items[0]["state"]="off"
        self.contact["state"]="on"
        self.p.tick(self.now(7,1));self.p.tick(self.now(7,2))
        self.contact["state"]="off"
        self.p.tick(self.now(7,3));self.p.tick(self.now(7,5))
        self.assertEqual(self.ha.calls,before)

    def test_battery_types_and_missing(self):
        e=self.linked()
        a,b=self.p.snapshot()["batteries"][e]
        self.assertEqual((a["level"],a["low"],b["level"],b["low"]),(18,True,None,False))
        self.ha.items[-2]["state"]="unavailable";self.ha.items[-1]["state"]="on"
        a,b=self.p.snapshot()["batteries"][e]
        self.assertIsNone(a["level"]);self.assertIsNone(a["low"]);self.assertTrue(b["low"])
        z=deepcopy(self.p.data["zones"][e]);z["batteries"]=[]
        self.p.update_zone(z)
        self.ha.items[0]["attributes"]["battery_level"]=85
        self.assertEqual(self.p.snapshot()["batteries"][e][0]["level"],85)

    def test_invalid_sensor_rejected(self):
        e=self.linked()
        z=self.p.data["zones"][e]
        for edit in ({"window":"binary_sensor.knop"},{"batteries":["binary_sensor.raam"]},{"window":e}):
            with self.assertRaises(ValueError):self.p.update_zone(z|edit)

    def test_activity_dedup_limit_and_persistence(self):
        e=self.linked()
        self.ha.items[0]["attributes"]["temperature"]=20.5
        for m in range(10):self.p.tick(self.now(7,m))
        events=self.p.snapshot()["events"]
        self.assertEqual(sum("Afwijking" in x["message"] for x in events),1)
        for i in range(205):self.p.event(e,str(i))
        self.p.save()
        stored=Planner(self.ha,self.path).data["events"]
        self.assertEqual(len(stored),200)
        self.assertEqual(stored[0]["message"],"204")

    def test_invalid_helper(self):
        with self.assertRaises(ValueError):
            self.p.update_settings(DEFAULT_SETTINGS|{"vacation_entity":"switch.test"})
    def test_preheat_cap_latch_restart_and_boundary(self):
        e=self.z["entity"]
        self.p.update_zone(self.z|{"preheat":45})
        self.p.tick(self.now(5,14))
        self.assertFalse(self.ha.calls)
        self.p.tick(self.now(5,15))
        self.assertEqual(self.ha.calls,[(e,22)])
        self.ha.items[0]["attributes"]["current_temperature"]=21.9
        p=Planner(self.ha,self.path)
        p.current=lambda:self.now(5,20)
        p.tick()
        plan=p.snapshot()["plans"][e]
        self.assertTrue(plan["preheating"])
        self.assertFalse(plan["deviating"])
        p.tick(self.now(6))
        self.assertEqual(self.ha.calls,[(e,22)])
        p.tick(self.now(9))
        self.assertEqual(self.ha.calls[-1],(e,19))

    def test_preheat_manual_before_and_during(self):
        self.p.update_zone(self.z|{"preheat":60})
        a=self.ha.items[0]["attributes"]
        self.p.tick(self.now(4))
        a["temperature"]=18.5
        self.p.tick(self.now(5))
        self.assertFalse(self.ha.calls)
        a["temperature"]=19
        self.p.tick(self.now(5,2))
        a["temperature"]=20
        self.p.tick(self.now(5,30))
        self.assertEqual(len(self.ha.calls),1)
        self.p.tick(self.now(6))
        self.assertEqual(len(self.ha.calls),2)

    def test_preheat_override_and_modes(self):
        e=self.z["entity"]
        self.p.update_zone(self.z|{"preheat":60})
        self.p.tick(self.now(4))
        self.p.data["overrides"][e]={"temp":20,"until":self.now(7).timestamp()}
        self.p.tick(self.now(5))
        self.assertEqual(self.ha.calls,[(e,20)])
        for mode in ("away","vacation"):
            self.p.data["mode"]["settings"]["manual"]=mode
            self.p.tick(self.now(5,1))
            self.p.tick(self.now(5,2))
            self.assertEqual(self.ha.calls[-1],(e,19))

    def test_preheat_contact_and_missing_measurement(self):
        contact={"entity_id":"binary_sensor.window","state":"off","attributes":{"device_class":"window"}}
        self.ha.items.append(contact)
        self.p.update_zone(self.z|{"preheat":60,"window":contact["entity_id"]})
        self.p.tick(self.now(4))
        for m,reading in enumerate(["unknown","on","off"]):
            contact["state"]=reading
            if m==2:self.ha.items[0]["attributes"]["current_temperature"]=None
            self.p.tick(self.now(5,m))
        self.assertFalse(self.ha.calls)

    def test_preheat_learning_and_temperature_gap(self):
        e=self.z["entity"]
        self.p.update_zone(self.z|{"preheat":60})
        a=self.ha.items[0]["attributes"]
        a["current_temperature"]=21
        self.p.tick(self.now(5,29))
        self.assertFalse(self.ha.calls)
        self.p.tick(self.now(5,30))
        self.assertEqual(self.ha.calls,[(e,22)])
        for i in range(1,12):
            a["current_temperature"]=21+(i-1)/10
            self.p.tick(self.now(5,30+i))
        p=Planner(self.ha,self.path)
        self.assertLess(p.data["heat_rates"][e],30)
        p.tick(self.now(9))
        a["current_temperature"]=21
        p.tick(self.now(17,30))
        self.assertEqual(self.ha.calls[-1],(e,19))
        p.tick(self.now(17,40))
        self.assertEqual(self.ha.calls[-1],(e,22))

    def test_preheat_midnight_and_disable(self):
        z=self.zone_with_profiles()
        z["preheat"]=60
        z["profiles"]["home"]["days"][2]=[{"start":15,"end":90,"temp":21}]
        self.p.update_zone(z)
        self.p.tick(self.now(22))
        self.p.tick(self.now(23,30))
        self.assertEqual(self.ha.calls,[(z["entity"],21)])
        self.p.update_zone(z|{"preheat":0})
        self.p.tick(self.now(23,31))
        self.assertEqual(self.ha.calls[-1],(z["entity"],19))

    def test_preheat_warm_room_or_no_time_blocks(self):
        z=self.z|{"preheat":60}
        self.p.update_zone(z)
        self.ha.items[0]["attributes"]["current_temperature"]=22
        self.p.tick(self.now(4))
        self.p.tick(self.now(5,59))
        self.assertFalse(self.ha.calls)
        self.p.update_zone(z|{"days":[[] for _ in range(7)]})
        self.ha.items[0]["attributes"]["current_temperature"]=17
        self.p.tick(self.now(5,59))
        self.p.tick(self.now(6))
        self.assertFalse(self.ha.calls)

    def test_preheat_invalid_limit(self):
        for limit in [True,121,-10,"60"]:
            with self.assertRaises(ValueError):self.p.update_zone(self.z|{"preheat":limit})

    def trip_setup(self,hours=6):
        self.p.current=lambda:self.now(4)
        self.p.update_zone(self.zone_with_profiles())
        self.trip={"start":"2026-12-29T05:00","end":"2026-12-29T18:00","hours":hours}
        self.p.update_settings(DEFAULT_SETTINGS|{"trip":self.trip,"vacation_entity":"input_boolean.demo_vacation"})

    def test_return_and_restart(self):
        self.trip_setup()
        self.p.tick(self.now(4))
        self.p.tick(self.now(5))
        self.assertEqual(self.ha.calls[-1][1],14)
        self.ha.items[0]["attributes"]["current_temperature"]=16
        self.p.tick(self.now(14,59))
        self.assertEqual(self.ha.calls[-1][1],14)
        self.p.tick(self.now(15))
        self.assertEqual(self.ha.calls[-1][1],22)
        p=Planner(self.ha,self.path)
        p.current=lambda:self.now(17)
        self.ha.items[0]["attributes"]["current_temperature"]=21.9
        self.ha.items[3]["state"]="on"
        p.tick()
        view=p.snapshot()["plans"][self.z["entity"]]
        self.assertTrue(view["returning"])
        self.assertEqual(view["scheduled"],22)
        self.assertEqual(view["next_boundary"],self.now(18).isoformat())
        p.tick(self.now(18))
        self.assertEqual(p.data["mode"]["active"],"home")
        p.tick(self.now(20))
        self.assertEqual(self.ha.calls[-1][1],14)
        self.assertEqual(self.ha.items[3]["state"],"on")

    def test_trip_limit_manual_and_cancel(self):
        self.trip_setup(1)
        self.p.tick(self.now(5))
        self.p.tick(self.now(16,59))
        self.assertEqual(self.ha.calls[-1][1],14)
        self.ha.items[0]["attributes"]["temperature"]=17
        self.p.tick(self.now(17))
        self.assertEqual(len(self.ha.calls),1)
        self.p.update_settings(DEFAULT_SETTINGS|{"trip":None})
        self.p.tick(self.now(17,5))
        self.assertEqual(self.ha.calls[-1][1],19)

    def test_trip_no_early_heating(self):
        self.trip_setup(0)
        self.p.tick(self.now(17,59))
        self.assertEqual(self.ha.calls[-1][1],14)
        self.p.tick(self.now(18))
        self.assertEqual(self.ha.calls[-1][1],22)

    def test_trip_invalid_dates(self):
        self.trip_setup()
        for bad in [{"hours":-2},{"end":"2026-12-29T04:30"},{"end":"2027-03-28T02:15"},{"end":"2027-10-31T02:15"},{"start":"invalid"}]:
            with self.assertRaises(ValueError):self.p.update_settings(DEFAULT_SETTINGS|{"trip":self.trip|bad})

    def test_timer_and_dashboard(self):
        from planner import dashboard_states,HomeAssistant
        timer={"entity_id":"timer.thuis","state":"idle","attributes":{}}
        self.ha.items.append(timer)
        self.p.update_zone(self.zone_with_profiles())
        self.p.current=lambda:self.now(7)
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away","home_timer":"timer.thuis","dashboard":True})
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],16)
        timer["state"]="active"
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],22)
        desired=dashboard_states(self.p.snapshot())
        self.assertEqual(desired["sensor.heating_planner_actief_programma"]["state"],"Thuis")
        self.assertEqual(float(desired["sensor.heating_planner_badkamer_geplande_temperatuur"]["state"]),22)
        self.assertEqual(desired["sensor.heating_planner_badkamer_volgende_wijziging"]["state"],self.now(9).isoformat())
        calls=[]
        self.ha.states=lambda:[{"entity_id":"sensor.heating_planner_actief_programma","attributes":{}},
            {"entity_id":"sensor.heating_planner_removed","attributes":{"heating_planner_source":"local_v1"}}]
        self.ha.call=lambda path,*a,**kw:calls.append((path,kw.get("method")))
        HomeAssistant.publish(self.ha,desired)
        self.assertEqual(len(calls),3)
        self.assertIn(("states/sensor.heating_planner_removed","DELETE"),calls)
        self.assertNotIn(("states/sensor.heating_planner_actief_programma",None),calls)
        del self.ha.states
        timer["state"]="idle"
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],16)

    def test_dashboard_return(self):
        helper={"entity_id":"input_datetime.verwachte_terugkomst","state":"2026-12-29 18:00:00","attributes":{"has_date":True,"has_time":True}}
        self.ha.items.append(helper)
        self.p.current=lambda:self.now(17)
        self.p.update_zone(self.zone_with_profiles())
        self.p.update_settings(DEFAULT_SETTINGS|{"manual":"away","return_entity":helper["entity_id"],"vacation_entity":"input_boolean.demo_vacation"})
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],16)
        self.ha.items[3]["state"]="on"
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],22)
        self.assertTrue(self.p.snapshot()["plans"][self.z["entity"]]["returning"])
        helper["state"]="2026-12-30 18:00:00"
        self.p.tick()
        self.assertEqual(self.ha.calls[-1][1],14)
        helper["state"]="unavailable"
        self.p.tick()
        self.assertTrue(self.p.snapshot()["mode"]["warning"])
        self.assertEqual(self.ha.calls[-1][1],14)
        helper["state"]="2026-12-29 18:00:00"
        self.p.tick(self.now(18))
        self.assertEqual(self.ha.calls[-1][1],22)
        self.assertEqual(self.ha.items[3]["state"],"on")
        self.ha.items[3]["state"]="off"
        self.p.tick(self.now(18,1))
        self.assertEqual(self.ha.calls[-1][1],16)

    def test_invalid_return_helper(self):
        self.ha.items.append({"entity_id":"input_datetime.test","attributes":{"has_time":True,"has_date":False}})
        with self.assertRaises(ValueError):
            self.p.update_settings(DEFAULT_SETTINGS|{"return_entity":"input_datetime.test","vacation_entity":"input_boolean.demo_vacation"})

if __name__=="__main__":unittest.main()
