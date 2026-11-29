import os
import sys
import unittest
import json

# Add backend directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from seeds.seed_data import seed_database

class TestApiEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_database()
        cls.app = create_app()
        cls.client = cls.app.test_client()

    def test_health_check(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["status"], "healthy")

    def test_auth_login(self):
        res = self.client.post("/api/auth/login", json={
            "email": "manager@datastraw.com",
            "password": "manager123"
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertIn("token", data)
        self.assertEqual(data["user"]["role"], "OPERATIONS_MANAGER")

    def test_get_employees_list(self):
        res = self.client.get("/api/employees")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["total"], 30)

    def test_get_brands_list(self):
        res = self.client.get("/api/brands")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["total"], 10)

    def test_get_processes_list(self):
        res = self.client.get("/api/processes")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["total"], 4)

    def test_dashboard_stats(self):
        res = self.client.get("/api/dashboard/stats")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("stats", data)
        self.assertGreaterEqual(data["stats"]["total_employees"], 30)
        self.assertIn("pod_distribution", data["charts"])
        self.assertEqual(
            data["stats"]["working_today"]
            + data["stats"]["weekly_off_today"]
            + data["stats"]["employees_on_leave_today"],
            data["stats"]["total_employees"],
        )

    def test_dashboard_24x7_daily_reconciliation(self):
        # Verify Sunday, regular Monday, Saturday, leave day, public holiday, and ungenerated future month
        for target_date in ["2026-11-29", "2026-11-30", "2026-12-05", "2026-12-15", "2026-12-25", "2027-02-15"]:
            res = self.client.get(f"/api/dashboard/stats?month=2026-12&date={target_date}")
            self.assertEqual(res.status_code, 200)
            payload = res.get_json()
            stats = payload["stats"]
            breakdown = payload["today_breakdown"]

            working_ids = [w["id"] for w in breakdown["working"]]
            off_ids = [w["id"] for w in breakdown["weekly_off"]]
            leave_ids = [w["id"] for w in breakdown["leaves"]]

            # Exact sum & zero overlap across buckets
            self.assertEqual(len(working_ids), stats["working_today"])
            self.assertEqual(len(off_ids), stats["weekly_off_today"])
            self.assertEqual(len(leave_ids), stats["employees_on_leave_today"])
            self.assertEqual(
                stats["working_today"] + stats["weekly_off_today"] + stats["employees_on_leave_today"],
                stats["total_employees"],
            )
            self.assertEqual(stats["total_accounted_workforce"], stats["total_employees"])
            all_ids = working_ids + off_ids + leave_ids
            self.assertEqual(len(all_ids), len(set(all_ids)), f"Overlap detected on {target_date}")

        # Verify Sunday (2026-11-29) has real scheduled weekly offs, closed Mon-Sat brands, and daily activity sync
        sun_payload = self.client.get("/api/dashboard/stats?date=2026-11-29").get_json()
        sun = sun_payload["stats"]
        mon_payload = self.client.get("/api/dashboard/stats?date=2026-11-30").get_json()
        mon = mon_payload["stats"]
        self.assertGreater(sun["weekly_off_today"], 0)
        self.assertGreater(mon["working_today"], sun["working_today"])
        self.assertEqual(sun_payload["recent_activity"][0]["time"], "2026-11-29")
        self.assertEqual(mon_payload["recent_activity"][0]["time"], "2026-11-30")
        self.assertTrue(any(b["today_status"] == "Closed (Sunday)" for b in sun_payload["charts"]["brand_coverage"]))
        self.assertTrue(all(b["today_status"] == "Active Today" for b in mon_payload["charts"]["brand_coverage"]))

        # Verify Public Holiday (2026-12-25) is detected and reflected in headcount + brand coverage
        hol_payload = self.client.get("/api/dashboard/stats?date=2026-12-25").get_json()
        hol = hol_payload["stats"]
        self.assertTrue(hol["is_today_holiday"])
        self.assertGreater(hol["weekly_off_today"], 0)
        self.assertTrue(any("Holiday Off" in b["today_status"] for b in hol_payload["charts"]["brand_coverage"]))

    def test_leave_creation_and_approval(self):
        # Fetch an employee
        emp_res = self.client.get("/api/employees")
        emp = emp_res.get_json()["employees"][0]

        # Request a new leave
        leave_res = self.client.post("/api/availability", json={
            "employee_id": emp["_id"],
            "start_date": "2027-01-10",
            "end_date": "2027-01-12",
            "type": "CASUAL_LEAVE",
            "status": "PENDING",
            "reason": "Family vacation"
        })
        self.assertEqual(leave_res.status_code, 201)
        leave_data = leave_res.get_json()["record"]

        # Approve the leave
        approve_res = self.client.post(f"/api/availability/{leave_data['_id']}/approve", json={
            "approved_by": emp["_id"]
        })
        self.assertEqual(approve_res.status_code, 200)
        self.assertEqual(approve_res.get_json()["record"]["status"], "APPROVED")

    def test_roster_generation_and_validation(self):
        res = self.client.post("/api/rosters/generate", json={"year": 2026, "month": 12})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()["result"]
        self.assertIn("roster_id", data)

        # Validate
        val_res = self.client.post(f"/api/rosters/{data['roster_id']}/validate")
        self.assertEqual(val_res.status_code, 200)

if __name__ == "__main__":
    unittest.main()
