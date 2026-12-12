import tempfile
import unittest
from pathlib import Path
from core import calculate, recipe, weighing, totals, Store, validate_backup
import json
from reports import pdf_report, csv_report, history_pdf, report_filename
from datetime import datetime


class PiggyTests(unittest.TestCase):
    def test_report_filename(self):
        stamp=datetime(2026,12,12,12,34)
        self.assertEqual(report_filename("Kolinje 2026",stamp),"Kolinje 2026-20261212-1234.pdf")
        self.assertEqual(report_filename("Čepin / Đakovo",stamp),"Čepin - Đakovo-20261212-1234.pdf")
        self.assertEqual(report_filename("...",stamp),"Kolinje-20261212-1234.pdf")
        self.assertEqual(report_filename("Ukupna evidencija",stamp),"Ukupna evidencija-20261212-1234.pdf")
        self.assertLess(len(report_filename("Ž"*200,stamp).encode()),255)

    def test_formula(self):
        r=calculate(["7,5","5"],[2,0.3,0.2,0.5,0.4])
        self.assertEqual(r["meat_g"],12500)
        self.assertEqual(r["spices_g"],[250,37.5,25,62.5,50])
        self.assertEqual(r["total_g"],12925)

    def test_batches_are_independent(self):
        r=recipe("Test",[2,.3,.2,.5,.4])
        first=weighing(r,["7.5"])
        second=weighing(r,["5"])
        self.assertEqual(first["spices_g"],[150,22.5,15,37.5,30])
        self.assertEqual(second["spices_g"],[100,15,10,25,20])
        self.assertEqual(totals([first,second])["spices_g"],[250,37.5,25,62.5,50])
        self.assertEqual(totals([first,second])["total_g"],12925)
        self.assertNotEqual(first["id"],second["id"])

    def test_weight_expression(self):
        r=recipe("Test",[2,.3,.2,.5,.4])
        for expression in ("3.5 + 3 + 4","3,5+3+4"):
            b=weighing(r,[expression])
            self.assertEqual(b["meat_g"],10500)
            self.assertEqual(b["spices_g"],[210,31.5,21,52.5,42])
        for expression in ("3+","3++4","-3+4","3*4","1e3","0+0","__import__('os')"):
            with self.assertRaises(ValueError):
                weighing(r,[expression])

    def test_restore_backup(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"piggy.json")
            r=recipe("Test",[2,0,0,0,0])
            s.put_recipe(r)
            eid=s.add_event("Kolinje",weighing(r,["3+4"]))
            raw=json.dumps(s.data).encode()
            s.remove_event(eid)
            s.restore(raw)
            self.assertEqual(Store(s.path).event(eid)["batches"][0]["meat_g"],7000)
            self.assertTrue(s.path.with_name("piggy-before-import.json").exists())
            original=s.path.read_bytes()
            for bad in (b"{}",b"invalid",b'{"version":2,"recipes":[],"events":[]}'):
                with self.assertRaises(ValueError):
                    s.restore(bad)
                self.assertEqual(s.path.read_bytes(),original)
            broken=json.loads(raw)
            broken["events"][0]["batches"][0]["spices_g"]=[1]
            with self.assertRaises(ValueError):
                validate_backup(json.dumps(broken).encode())

    def test_invalid(self):
        for v in ("-1","nan","inf","0",""):
            with self.assertRaises(ValueError):
                calculate([v],[2,0,0,0,0])

    def test_persistence_snapshot_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"piggy.json"
            s=Store(p)
            r=recipe("Test",[2,0,0,0,0])
            s.put_recipe(r)
            eid=s.add_event("Kolinje")
            b=weighing(r,["1"])
            s.add_batch(eid,b)
            s.put_recipe(recipe("Edited",[3,0,0,0,0],r["id"]))
            s=Store(p)
            e=s.event(eid)
            self.assertEqual(e["batches"][0]["recipe"]["rates"][0],2)
            self.assertEqual(totals(e["batches"])["spices_g"][0],20)
            self.assertTrue(pdf_report(e).startswith(b"%PDF-1.4"))
            self.assertIn(b"UKUPNO",csv_report(e))
            s.remove_batch(eid,b["id"])
            self.assertEqual(Store(p).event(eid)["batches"],[])

    def test_history_and_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"piggy.json"
            s=Store(p)
            r=recipe("Čili",[2,0,0,0,0])
            s.put_recipe(r)
            first=s.add_event("Prvo")
            second=s.add_event("Drugo")
            batch=weighing(r,["2"])
            s.add_batch(first,batch)
            s.add_batch(second,weighing(r,["3"]))
            self.assertEqual(totals([b for e in s.data["events"] for b in e["batches"]])["meat_g"],5000)
            report=history_pdf(s.data["events"])
            self.assertIn(b"/Count 3",report)
            self.assertIn(b"<353030302c302067>",report)
            s.remove_batch(first,batch["id"])
            self.assertEqual(totals(s.event(first)["batches"])["meat_g"],0)
            s.remove_event(second)
            s=Store(p)
            self.assertEqual(len(s.data["events"]),1)
            self.assertIn(b"/Count 2",history_pdf(s.data["events"]))
            s.remove_recipe(r["id"])
            self.assertEqual(Store(p).data["recipes"],[])

    def test_corrupt_storage_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"piggy.json"
            p.write_text("invalid")
            with self.assertRaises(ValueError):
                Store(p)
            self.assertEqual(p.read_text(),"invalid")


if __name__=="__main__":
    unittest.main()
