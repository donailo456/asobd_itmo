import json
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler

from errors import BadRequest, NotFound
from validation import parameter, valid_id


class Handler(BaseHTTPRequestHandler):
    service = None

    def respond(self, status, body=None):
        raw = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if raw:
            self.wfile.write(raw)

    def dispatch(self):
        parsed = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        path = parsed.path
        if path == "/ping":
            return 200, None
        if path == "/tariffs":
            return 200, self.service.get_tariff(parameter(params, "date"))

        match = re.fullmatch(r"/(users|realty)/([0-9]+)(?:/(readings|invoices|payments))?", path)
        if not match:
            raise NotFound()
        group, raw_id, child = match.groups()
        digits = raw_id.lstrip("0") or "0"
        if len(digits) > 20:
            raise NotFound()
        item_id = int(digits)
        if not valid_id(item_id):
            raise NotFound()
        if group == "users":
            if child is not None:
                raise NotFound()
            return 200, self.service.get_user(item_id)
        return 200, self.get_realty(item_id, child, params)

    def get_realty(self, realty_id, child, params):
        if child is None:
            return self.service.get_realty(realty_id)
        if child == "readings":
            date_from = parameter(params, "date_from")
            date_to = parameter(params, "date_to")
            if date_from > date_to:
                raise BadRequest('invalid "date_from" parameter')
            return self.service.list_readings(realty_id, date_from, date_to)

        limit = parameter(params, "limit", "10", "int")
        offset = parameter(params, "offset", "0", "int")
        if child == "payments":
            return self.service.list_payments(realty_id, limit, offset)
        return self.service.list_invoices(realty_id, limit, offset)

    def do_GET(self):
        self.run_request()

    def run_request(self):
        try:
            status, body = self.dispatch()
        except BadRequest as exc:
            status, body = 400, {"message": str(exc)}
        except NotFound:
            status, body = 404, {"message": "Not found"}
        except Exception as exc:
            print("Request failed:", repr(exc), flush=True)
            status, body = 503, {"message": "Database unavailable"}
        self.respond(status, body)
