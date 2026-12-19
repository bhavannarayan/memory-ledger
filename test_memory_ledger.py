import os
import tempfile
import unittest

from memory_ledger import MemoryLedger


class MemoryLedgerTests(unittest.TestCase):
    def setUp(self):
        self.m = MemoryLedger(":memory:")
        self.addCleanup(self.m.close)

    # --- remember and recall -------------------------------------------------
    def test_save_and_recall(self):
        self.m.remember("u1", "home city", "Delhi", "signup form")
        hits = self.m.recall("u1", "what is the home city")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["value"], "Delhi")
        self.assertFalse(hits[0]["needs_review"])

    def test_same_value_twice_is_stored_once(self):
        first = self.m.remember("u1", "home city", "Delhi")
        again = self.m.remember("u1", "Home  City", "delhi")  # different spelling, same fact
        self.assertEqual(again["result"], "duplicate")
        self.assertEqual(again["fact_id"], first["fact_id"])
        self.assertEqual(self.m.stats()["facts"], {"active": 1})

    def test_users_do_not_see_each_others_facts(self):
        self.m.remember("u1", "home city", "Delhi")
        self.m.remember("u2", "home city", "Pune")
        self.assertEqual(self.m.recall("u1", "home city")[0]["value"], "Delhi")
        self.assertEqual(self.m.recall("u2", "home city")[0]["value"], "Pune")
        self.assertEqual(self.m.recall("u3", "home city"), [])

    def test_better_topic_match_ranks_first(self):
        self.m.remember("u1", "home phone", "111")
        self.m.remember("u1", "home city", "Delhi")
        top = self.m.recall("u1", "what is the home city")[0]
        self.assertEqual(top["topic"], "home city")

    def test_no_match_returns_nothing(self):
        self.m.remember("u1", "home city", "Delhi")
        self.assertEqual(self.m.recall("u1", "favorite food"), [])

    def test_empty_input_is_rejected(self):
        with self.assertRaises(ValueError):
            self.m.remember("u1", "", "Delhi")
        with self.assertRaises(ValueError):
            self.m.remember("u1", "home city", "   ")
        with self.assertRaises(ValueError):
            self.m.remember("", "home city", "Delhi")

    # --- conflicts and human review -------------------------------------------
    def test_different_value_is_flagged_and_not_trusted(self):
        self.m.remember("u1", "home city", "Delhi", "signup form")
        res = self.m.remember("u1", "home city", "Pune", "chat")
        self.assertEqual(res["result"], "conflict")
        hit = self.m.recall("u1", "home city")[0]
        self.assertEqual(hit["value"], "Delhi")      # old value still wins
        self.assertTrue(hit["needs_review"])         # but it is marked for review
        self.assertEqual(len(self.m.open_conflicts("u1")), 1)

    def test_accepting_a_conflict_switches_to_the_new_value(self):
        self.m.remember("u1", "home city", "Delhi")
        c = self.m.remember("u1", "home city", "Pune")["conflict_id"]
        self.assertEqual(self.m.resolve_conflict(c, accept_new=True, reviewer="asha"), "accepted")
        hit = self.m.recall("u1", "home city")[0]
        self.assertEqual(hit["value"], "Pune")
        self.assertFalse(hit["needs_review"])
        self.assertEqual(self.m.open_conflicts(), [])

    def test_rejecting_a_conflict_keeps_the_old_value(self):
        self.m.remember("u1", "home city", "Delhi")
        c = self.m.remember("u1", "home city", "Pune")["conflict_id"]
        self.m.resolve_conflict(c, accept_new=False, reviewer="asha")
        self.assertEqual(self.m.recall("u1", "home city")[0]["value"], "Delhi")
        self.assertEqual(self.m.stats()["facts"], {"active": 1, "rejected": 1})

    def test_second_claim_is_blocked_while_a_review_is_open(self):
        self.m.remember("u1", "home city", "Delhi")
        first = self.m.remember("u1", "home city", "Pune")
        second = self.m.remember("u1", "home city", "Mumbai")
        self.assertEqual(second["result"], "blocked")
        self.assertEqual(second["conflict_id"], first["conflict_id"])

    def test_a_conflict_can_only_be_resolved_once(self):
        self.m.remember("u1", "home city", "Delhi")
        c = self.m.remember("u1", "home city", "Pune")["conflict_id"]
        self.m.resolve_conflict(c, True, "asha")
        with self.assertRaises(ValueError):
            self.m.resolve_conflict(c, False, "bob")
        with self.assertRaises(ValueError):
            self.m.resolve_conflict(9999, True, "asha")

    # --- forget ---------------------------------------------------------------
    def test_forget_removes_a_fact_from_recall(self):
        self.m.remember("u1", "home city", "Delhi")
        self.assertEqual(self.m.forget("u1", "home city")["result"], "forgotten")
        self.assertEqual(self.m.recall("u1", "home city"), [])
        self.assertEqual(self.m.forget("u1", "home city")["result"], "nothing_to_forget")

    def test_forget_is_blocked_while_a_review_is_open(self):
        self.m.remember("u1", "home city", "Delhi")
        self.m.remember("u1", "home city", "Pune")
        self.assertEqual(self.m.forget("u1", "home city")["result"], "blocked")

    # --- audit log ------------------------------------------------------------
    def test_every_action_is_in_the_audit_log_in_order(self):
        self.m.remember("u1", "home city", "Delhi")
        c = self.m.remember("u1", "home city", "Pune")["conflict_id"]
        self.m.recall("u1", "home city")
        self.m.resolve_conflict(c, True, "asha")
        self.m.forget("u1", "home city")
        actions = [row["action"] for row in self.m.audit("u1")]
        self.assertEqual(actions, ["remember", "conflict", "recall", "resolve", "forget"])

    def test_reads_can_be_left_out_of_the_log(self):
        quiet = MemoryLedger(":memory:", log_reads=False)
        self.addCleanup(quiet.close)
        quiet.remember("u1", "home city", "Delhi")
        quiet.recall("u1", "home city")
        self.assertEqual([r["action"] for r in quiet.audit()], ["remember"])

    # --- persistence ----------------------------------------------------------
    def test_facts_survive_closing_and_reopening(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ledger.db")
            first = MemoryLedger(path)
            first.remember("u1", "home city", "Delhi")
            first.close()
            second = MemoryLedger(path)
            try:
                self.assertEqual(second.recall("u1", "home city")[0]["value"], "Delhi")
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
