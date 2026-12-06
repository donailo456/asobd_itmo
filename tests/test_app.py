import http.client
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from errors import NotFound
from http_api import Handler
from service import EnergosbytService


class ServiceTests(unittest.TestCase):
    def test_payment_count_ignores_pagination(self):
        repos = SimpleNamespace(
            realty=SimpleNamespace(get=lambda realty_id: {"id": realty_id}),
            payments=SimpleNamespace(
                count_for_realty=lambda realty_id: 2,
                list_for_realty=lambda realty_id, limit, offset: [],
            ),
        )
        self.assertEqual(EnergosbytService(repos).list_payments(1, 0, 2), {
            "payments": [], "count": 2,
        })


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer

        def payments(realty_id, limit, offset):
            if realty_id != 1:
                raise NotFound()
            rows = [
                {"price": 200, "invoice_deadline": "2026-11-10", "created_at": "2026-11-05 12:00:00"},
                {"price": 150, "invoice_deadline": "2026-10-10", "created_at": "2026-10-05 12:00:00"},
            ]
            return {"payments": rows[offset:offset + limit], "count": len(rows)}

        Handler.service = SimpleNamespace(
            list_payments=payments,
            get_user=lambda user_id: {"id": user_id, "fio": "Иванов", "phone": "+7900", "phone_prev": ""},
            list_readings=lambda realty_id, date_from, date_to: {"readings": [], "count": 0},
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        payload = None if body is None else json.dumps(body)
        connection.request(method, path, body=payload, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        result = response.status, response.read()
        connection.close()
        return result

    def test_routes_and_validation(self):
        self.assertEqual(self.request("GET", "/ping"), (200, b""))
        status, body = self.request("GET", "/users/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["id"], 1)
        status, body = self.request("GET", "/realty/1/readings?date_from=bad&date_to=2026-10-01")
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body), {"message": 'invalid "date_from" parameter'})


    def test_payments_pagination_and_errors(self):
        status, body = self.request("GET", "/realty/1/payments?limit=1&offset=1")
        self.assertEqual(status, 200)
        page = json.loads(body)
        self.assertEqual(page["count"], 2)
        self.assertEqual([payment["price"] for payment in page["payments"]], [150])
        self.assertEqual(self.request("GET", "/realty/1/payments?limit=0")[0], 200)
        self.assertEqual(self.request("GET", "/realty/1/payments?offset=-1")[0], 400)
        self.assertEqual(self.request("GET", "/realty/1/payments?limit=" + "9" * 100)[0], 400)
        self.assertEqual(self.request("GET", "/realty/2/payments")[0], 404)


if __name__ == "__main__":
    unittest.main()
