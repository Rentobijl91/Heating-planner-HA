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
        self.p.override({"entity":"climate.badkamer","clear":True})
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
    def test_invalid_helper(self):
        with self.assertRaises(ValueError):
            self.p.update_settings(DEFAULT_SETTINGS|{"vacation_entity":"switch.test"})
if __name__=="__main__":unittest.main()
