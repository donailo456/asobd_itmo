import re
from datetime import date

from errors import BadRequest


def valid_id(value):
    return type(value) is int and 0 < value < 2**64


def valid_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def parameter(params, name, default=None, kind="date"):
    value = params.get(name, [default])[0]
    if kind == "date":
        if valid_date(value):
            return value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        digits = value.lstrip("0") or "0"
        if len(digits) <= 20 and int(digits) < 2**64:
            return int(digits)
    raise BadRequest(f'invalid "{name}" parameter')
