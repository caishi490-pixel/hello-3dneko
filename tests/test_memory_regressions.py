"""Regression coverage for the local sandbox's checkpoint and proposal boundaries."""

import tempfile
import unittest
from pathlib import Path

from neko_sandbox.memory import encode
from neko_sandbox.vault import Library


class MemoryRegressionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = Library(self.root)
        self.addCleanup(lambda: self.lib.close())
        self.source = {"slot": "classic/s1/-", "part": "刘海", "asset": "hair", "tickets": []}
        self.note = {"layer": "craft", "scope": "style", "feature": "分叉起点", "body": "78%"}
        self.style("A")

    def view(self):
        return self.lib.execute("view", self.source, {})

    def act(self, op, **data):
        return self.lib.execute(op, self.source, {"version": self.view()["version"], **data})

    def style(self, name):
        return self.act("context", part=self.source["part"], style=name)

    def pin(self, cursor="side"):
        view = self.view()
        return self.act(
            "pin", run=view["run"], tip=view["tip"], goal="hair", cursor=cursor, next="front"
        )

    def damage(self, cp):
        digest = self.lib.scalar("SELECT state_hash FROM snapshot WHERE checkpoint=?", (cp,))
        (self.lib.objects / digest).write_bytes(b"truncated")

    def test_only_checkpoint_damaged_on_reopen(self):
        tip = self.pin()["tip"]
        self.lib.effect("export", {}, "pending")
        self.lib.stop()
        self.damage(tip)
        self.lib.close()
        self.lib = Library(self.root)
        resume = self.view()["resume"]
        self.assertIsNone(resume["checkpoint"])
        self.assertEqual(resume["tip"], tip)
        self.assertEqual(resume["state"], {})
        self.assertEqual(resume["mode"], "review")
        self.assertCountEqual(
            resume["holds"], ["no_intact_checkpoint", "user_stop", "reconcile_effects"]
        )
        self.assertFalse(resume["auto_execute"])
        self.lib.stop(False)
        self.assertEqual(self.pin()["resume"]["state"]["cursor"], "side")

    def test_corrupt_tip_still_falls_back_to_intact_parent(self):
        parent = self.pin()["tip"]
        tip = self.pin("back")["tip"]
        self.damage(tip)
        resume = self.view()["resume"]
        self.assertEqual((resume["tip"], resume["checkpoint"]), (tip, parent))
        self.assertEqual(resume["holds"], ["damaged_tip"])
        self.assertEqual(resume["state"]["cursor"], "side")

    def test_only_identical_content_repairs_an_object(self):
        digest = self.lib.store(self.note)
        (self.lib.objects / digest).write_bytes(b"broken")
        self.assertNotEqual(self.lib.store({"body": "other"}), digest)
        with self.assertRaises(ValueError):
            self.lib.fetch(digest)
        self.assertEqual(self.lib.store(self.note), digest)
        self.assertEqual(self.lib.fetch(digest), self.note)

    def test_proposal_cannot_follow_a_style_switch_with_fresh_version(self):
        pid = self.act("propose", **self.note)["pending"]
        self.style("B")
        with self.assertRaises(ValueError):
            self.act("write", **self.note, proposal=pid, event="wrong-style")
        self.assertEqual(self.act("pack")["records"], [])
        self.style("A")
        result = self.act("write", **dict(self.note, body="74%"), proposal=pid, event="review")
        self.assertEqual(result["inbox"], [])
        self.assertEqual(result["active"][0]["body"], "74%")
        proof = self.act("history", seq=result["active"][0]["seq"])[0]["proof"]
        self.assertEqual(proof["proposal"]["target"], "A")

    def test_proposal_cannot_be_promoted_to_profile(self):
        pid = self.act("propose", **self.note)["pending"]
        with self.assertRaises(ValueError):
            self.act("write", **dict(self.note, scope="profile"), proposal=pid, event="broader")
        self.assertEqual(self.act("discard", id=pid)["inbox"], [])

    def test_legacy_proposals_can_be_discarded_without_guessing_scope(self):
        item = dict(self.note, id="legacy")
        self.lib.db.execute(
            "INSERT INTO inbox VALUES(?,?,?)", ("legacy", self.view()["run"], encode(item).decode())
        )
        with self.assertRaises(ValueError):
            self.act("write", **self.note, proposal="legacy", event="guess")
        self.assertEqual(self.act("discard", id="legacy")["inbox"], [])

    def test_resume_and_pin_honor_branch_ignores(self):
        seq = self.act("write", **self.note, event="note")["active"][0]["seq"]
        main = self.pin()
        self.act("fork", cp=main["tip"])
        ignored = self.act("ignore", seqs=[seq])
        self.assertEqual(self.act("pack")["records"], [])
        self.assertEqual(ignored["resume"]["retired"], [seq])
        self.assertEqual(self.pin()["resume"]["holds"], [])
        self.assertEqual(self.act("ignore", seqs=[])["resume"]["new"], [seq])
        self.assertEqual(self.act("branch", run=main["run"])["resume"]["holds"], [])

    def test_resume_uses_current_style_for_retired_and_new_records(self):
        original = self.act("write", **self.note, event="A")["active"][0]["seq"]
        self.pin()
        self.style("B")
        view = self.act("write", **self.note, event="B")
        resume = view["resume"]
        self.assertCountEqual(resume["holds"], ["context_changed", "memory_changed"])
        self.assertEqual(resume["retired"], [original])
        self.assertEqual(resume["new"], [self.act("pack")["records"][0]["seq"]])
        self.assertEqual(self.style("A")["resume"]["holds"], [])

    def test_style_switch_requires_review_even_with_no_records(self):
        self.pin()
        resume = self.style("B")["resume"]
        self.assertEqual(resume["holds"], ["context_changed"])
        self.assertEqual(resume["mode"], "review")
        self.assertFalse(resume["auto_execute"])
