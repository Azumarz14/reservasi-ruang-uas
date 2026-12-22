import os
import tempfile
import unittest

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
import app as appmod  # noqa: E402


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.c = appmod.app.test_client()

    def body(self, **kw):
        d = dict(room_id=1, borrower="Budi", nim="123", date="2030-01-01",
                 start_time="09:00", end_time="10:00")
        d.update(kw)
        return d

    def test_health_and_rooms(self):
        r = self.c.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertIn("X-Container-ID", r.headers)
        self.assertEqual(len(self.c.get("/rooms").json["data"]), 6)

    def test_crud_and_conflict(self):
        r = self.c.post("/reservations", json=self.body())
        self.assertEqual(r.status_code, 201)
        rid = r.json["data"]["id"]
        self.assertEqual(self.c.post("/reservations", json=self.body(start_time="09:30", end_time="10:30")).status_code, 409)
        self.assertEqual(self.c.post("/reservations", json=self.body(start_time="10:00", end_time="11:00")).status_code, 201)
        self.assertEqual(self.c.put(f"/reservations/{rid}", json={"purpose": "Rapat"}).status_code, 200)
        self.assertEqual(self.c.delete(f"/reservations/{rid}").status_code, 200)
        self.assertEqual(self.c.delete(f"/reservations/{rid}").status_code, 404)

    def test_validation(self):
        self.assertEqual(self.c.post("/reservations", json={}).status_code, 400)
        self.assertEqual(self.c.post("/reservations", json=self.body(start_time="11:00", end_time="10:00")).status_code, 400)
        self.assertEqual(self.c.post("/reservations", json=self.body(date="01-01-2030")).status_code, 400)
        self.assertEqual(self.c.post("/reservations", json=self.body(room_id=999)).status_code, 404)
        self.assertEqual(self.c.get("/reservations/9999").status_code, 404)
        self.assertEqual(self.c.put("/reservations/9999", json={"purpose": "x"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
