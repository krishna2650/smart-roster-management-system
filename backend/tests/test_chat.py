import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from seeds.seed_data import seed_database


class TestAIAssistantChat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_database()
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def _ask(self, message, context=None):
        payload = {"message": message}
        if context:
            payload["context"] = context
        res = self.client.post("/api/chat/message", json=payload)
        self.assertEqual(res.status_code, 200)
        return res.get_json()

    def test_01_greeting_and_live_metrics(self):
        data = self._ask("hi")
        reply = data["reply"]
        self.assertIn("32", reply)
        self.assertIn("12", reply)
        self.assertIn("99.0%", reply)
        self.assertIn("10 unresolved conflicts", reply)

    def test_02_multi_month_coverage_accuracy(self):
        dec = self._ask("What is the roster coverage for December 2026?")
        self.assertIn("December 2026", dec["reply"])
        self.assertIn("99.0%", dec["reply"])
        self.assertIn("10", dec["reply"])

        apr = self._ask("What is coverage for April 2027?")
        self.assertIn("April 2027", apr["reply"])
        self.assertIn("ROSTER-2027-04", apr["reply"])
        self.assertIn("8", apr["reply"])

    def test_03_month_and_brand_conflicts_accuracy(self):
        apr_confs = self._ask("Show conflicts for April 2027")
        self.assertIn("April 2027", apr_confs["reply"])
        self.assertIn("8 unresolved conflict", apr_confs["reply"])

        pureskin_confs = self._ask("What conflicts does PureSkin Naturals have in Dec 2026?")
        self.assertIn("PureSkin Naturals", pureskin_confs["reply"])
        self.assertIn("2026-12-05", pureskin_confs["reply"])
        self.assertNotIn("Velvet Thread Apparel", pureskin_confs["reply"])

    def test_04_brand_inquiry_uses_primary_resources_and_holiday_policy(self):
        # PureSkin has 1 primary (Rohan Mehta) + cross-trained backups -> MUST be Single-Resource
        pureskin = self._ask("Tell me about PureSkin")
        self.assertIn("PureSkin Naturals", pureskin["reply"])
        self.assertIn("Single-Resource Dedicated Model", pureskin["reply"])
        self.assertIn("Rohan Mehta", pureskin["reply"])
        self.assertNotIn("`None`", pureskin["reply"])

        # Short stem query
        eco = self._ask("Who manages EcoGlow?")
        self.assertIn("EcoGlow Skincare", eco["reply"])
        self.assertIn("Rahul Verma", eco["reply"])
        self.assertIn("365_DAYS", eco["reply"])
        self.assertIn("WORK_ON_HOLIDAYS", eco["reply"])

    def test_05_list_single_resource_brands_count(self):
        data = self._ask("List single-resource brands")
        reply = data["reply"]
        self.assertIn("10 / 12 = 83.3%", reply)
        self.assertIn("EcoGlow Skincare", reply)
        self.assertIn("PureSkin Naturals", reply)
        self.assertIn("VoltTech Mobile & Gadgets", reply)

    def test_06_pod_inquiry_lists_real_lead_and_members(self):
        alpha = self._ask("Who is in Alpha Pod?")
        reply = alpha["reply"]
        self.assertIn("Alpha Pod", reply)
        self.assertIn("Priya Sharma", reply)
        self.assertNotIn("Pod Lead:** Assigned Lead", reply)
        self.assertIn("Rohan Mehta", reply)
        self.assertIn("PureSkin Naturals", reply)

    def test_07_employee_and_conversational_followup_context(self):
        # First turn asks by first name
        t1 = self._ask("Who is Rahul?")
        self.assertIn("Rahul Verma", t1["reply"])
        self.assertIn("EcoGlow Skincare", t1["reply"])
        self.assertIsNotNone(t1.get("context", {}).get("last_employee_id"))

        # Follow-up pronoun uses returned context
        t2 = self._ask("What happens if this employee takes leave?", context=t1["context"])
        self.assertIn("Rahul Verma", t2["reply"])
        self.assertIn("EcoGlow Skincare", t2["reply"])
        self.assertIn("CRITICAL", t2["reply"])

    def test_08_specific_date_lookup_and_holiday(self):
        d_dec5 = self._ask("What happened on 2026-12-05?")
        self.assertIn("Rohan Mehta", d_dec5["reply"])
        self.assertIn("PureSkin Naturals", d_dec5["reply"])

        d_xmas = self._ask("What happened on Dec 25, 2026?")
        self.assertIn("Christmas", d_xmas["reply"])

    def test_09_live_backup_recommendation_and_formula(self):
        recs = self._ask("Who can cover PureSkin on 2026-12-05?")
        self.assertIn("PureSkin Naturals", recs["reply"])
        self.assertIn("2026-12-05", recs["reply"])
        self.assertIn("pts", recs["reply"])
        self.assertNotIn("Rohan Mehta", recs["reply"])  # On approved leave Dec 5

        formula = self._ask("How does candidate backup ranking work?")
        self.assertIn("+50 pts", formula["reply"])
        self.assertIn("+25 pts", formula["reply"])
        self.assertNotIn("$$", formula["reply"])  # No raw unrendered LaTeX

    def test_10_fatigue_and_shift_swap_live_checks(self):
        fat = self._ask("Show fatigue risks for December 2026")
        self.assertIn("ROSTER-2026-12", fat["reply"])
        self.assertIn("6 consecutive working days", fat["reply"])

        swap = self._ask("Can Priya Sharma and Rohan Mehta swap shifts on 2026-12-07 and 2026-12-08?")
        self.assertIn("5-Point Safety Check", swap["reply"])
        self.assertIn("Shift Existence", swap["reply"])
        self.assertIn("Skills & Process Compatibility", swap["reply"])

    def test_11_holidays_leaves_auth_reports_dashboard_and_rules(self):
        hol = self._ask("Show public holidays in 2026")
        self.assertIn("Christmas", hol["reply"])

        lvs = self._ask("Show pending leaves")
        self.assertIn("PENDING", lvs["reply"])

        creds = self._ask("What are the demo login credentials?")
        self.assertIn("manager@datastraw.com", creds["reply"])
        self.assertIn("admin@datastraw.com", creds["reply"])

        csv_info = self._ask("How do I export CSV reports?")
        self.assertIn("/reports", csv_info["action"]["url"])

        kpi = self._ask("Show dashboard KPI summary")
        self.assertIn("32", kpi["reply"])
        self.assertIn("83.3%", kpi["reply"])

        rules = self._ask("Explain the 10 scheduling rules")
        self.assertIn("Rule 10", rules["reply"])


if __name__ == "__main__":
    unittest.main()
