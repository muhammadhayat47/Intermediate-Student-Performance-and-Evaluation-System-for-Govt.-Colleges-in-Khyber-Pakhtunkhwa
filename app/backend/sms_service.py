"""
sms_service.py
--------------
Sends the good-news (bonus / extra performance) SMS to parents directly from
the server, through an SMS gateway the college signs up for.

Nothing here works until a gateway is configured - the app has no way to send
a real SMS by itself. Until then the page keeps working as before (drafts +
"open in my phone" buttons).

Configuration (environment variables win over the file):
    data/sms.json   (copy data/sms.example.json and fill it in)

    provider           "twilio"  or  "http"   (any gateway with a simple URL API)
    dry_run            true = pretend to send and only write the log (testing)
    number_format      how the gateway wants numbers:
                         "e164"  +923001234567   (Twilio, most international)
                         "92"    923001234567
                         "local" 03001234567
    max_per_batch      most SMS sent per click / per automatic run (default 50)
    auto_send          true = also send automatically on a schedule
    auto_interval_hours  hours between automatic runs (default 24)

  provider = "twilio":  account_sid, auth_token, and either from
                        (your Twilio number) or messaging_service_sid
  provider = "http":    url   e.g. https://gateway.example.pk/send?key=KEY&to={to}&text={message}
                        method          GET (default) or POST
                        body            POST form body template, e.g. to={to}&text={message}
                        success_text    optional text the reply must contain

Environment names: SMS_PROVIDER, SMS_DRY_RUN, SMS_NUMBER_FORMAT, SMS_MAX_PER_BATCH,
SMS_AUTO_SEND, SMS_AUTO_INTERVAL_HOURS, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
TWILIO_FROM, TWILIO_MESSAGING_SERVICE_SID, SMS_HTTP_URL, SMS_HTTP_METHOD,
SMS_HTTP_BODY, SMS_HTTP_SUCCESS_TEXT.

Safety rules built in:
  * a student is never sent the same kind of message twice (data/sms_log.json),
    unless someone clicks "Resend" on purpose;
  * at most `max_per_batch` messages per click / automatic run;
  * the server rebuilds every message itself - it never trusts text or numbers
    posted from the browser;
  * the log keeps only a masked phone number.
"""

import json
import os
import threading
import time
from base64 import b64encode
from datetime import datetime
from pathlib import Path
from urllib import error, parse
from urllib import request as urlrequest

from notifications import whatsapp_number

ROOT = Path(__file__).resolve().parents[2]
SMS_PATH = ROOT / "data" / "sms.json"
LOG_PATH = ROOT / "data" / "sms_log.json"

_LOCK = threading.Lock()
_AUTO_STATE = {"on": False, "last_run": None, "last_result": None}


# ---------------------------------------------------------------- configuration

def _file_cfg() -> dict:
    if not SMS_PATH.exists():
        return {}
    try:
        with open(SMS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def settings() -> dict:
    """Current SMS settings. `mode` is "live" (real gateway), "dry-run"
    (testing, nothing leaves the computer) or "off" (not set up)."""
    cfg = _file_cfg()

    def pick(env_key, json_key, default=None):
        value = os.environ.get(env_key)
        if value not in (None, ""):
            return value
        value = cfg.get(json_key)
        return default if value in (None, "") else value

    provider = str(pick("SMS_PROVIDER", "provider", "")).strip().lower()
    s = {
        "provider": provider,
        "dry_run": _truthy(pick("SMS_DRY_RUN", "dry_run", False)),
        "number_format": str(pick("SMS_NUMBER_FORMAT", "number_format", "e164")).lower(),
        "max_batch": int(pick("SMS_MAX_PER_BATCH", "max_per_batch", 50)),
        "auto_send": _truthy(pick("SMS_AUTO_SEND", "auto_send", False)),
        "auto_hours": float(pick("SMS_AUTO_INTERVAL_HOURS", "auto_interval_hours", 24)),
        "twilio_sid": pick("TWILIO_ACCOUNT_SID", "account_sid"),
        "twilio_token": pick("TWILIO_AUTH_TOKEN", "auth_token"),
        "twilio_from": pick("TWILIO_FROM", "from"),
        "twilio_service": pick("TWILIO_MESSAGING_SERVICE_SID", "messaging_service_sid"),
        "http_url": pick("SMS_HTTP_URL", "url"),
        "http_method": str(pick("SMS_HTTP_METHOD", "method", "GET")).upper(),
        "http_body": pick("SMS_HTTP_BODY", "body"),
        "http_success": pick("SMS_HTTP_SUCCESS_TEXT", "success_text"),
    }
    if s["number_format"] not in ("e164", "92", "local"):
        s["number_format"] = "e164"

    if provider == "twilio":
        configured = bool(s["twilio_sid"] and s["twilio_token"] and (s["twilio_from"] or s["twilio_service"]))
    elif provider == "http":
        configured = bool(s["http_url"])
    else:
        configured = False
    s["configured"] = configured
    s["mode"] = "dry-run" if s["dry_run"] else ("live" if configured else "off")
    return s


def format_number(mobile, number_format="e164") -> str:
    """'0300-1234567' -> '+923001234567' (or the other formats). Returns ''
    when it is not a normal 10-digit Pakistani mobile number."""
    digits = whatsapp_number(mobile)  # '923001234567'
    if len(digits) != 12 or not digits.startswith("92"):
        return ""
    if number_format == "92":
        return digits
    if number_format == "local":
        return "0" + digits[2:]
    return "+" + digits


def _mask(number: str) -> str:
    digits = "".join(ch for ch in number if ch.isdigit())
    return f"***{digits[-4:]}" if len(digits) >= 4 else "***"


# ---------------------------------------------------------------- the log

def _read_log() -> list:
    if not LOG_PATH.exists():
        return []
    try:
        with open(LOG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _append_log(entries: list) -> None:
    if not entries:
        return
    with _LOCK:
        log = _read_log()
        log.extend(entries)
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = LOG_PATH.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(log[-5000:], f, indent=1)
        tmp.replace(LOG_PATH)


def sent_lookup() -> dict:
    """{(student_id, tier): log entry} for messages really sent."""
    found = {}
    for e in _read_log():
        if e.get("status") == "sent":
            found[(e.get("student_id"), e.get("tier"))] = e
    return found


# ---------------------------------------------------------------- sending

def _read_error(exc: error.HTTPError) -> str:
    try:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            message = json.loads(body).get("message")
            if message:
                return f"HTTP {exc.code}: {message}"
        except ValueError:
            pass
        return f"HTTP {exc.code}: {body[:160]}"
    except Exception:  # noqa: BLE001
        return f"HTTP {exc.code}"


def _send_twilio(s: dict, to: str, text: str):
    url = f"https://api.twilio.com/2010-04-01/Accounts/{s['twilio_sid']}/Messages.json"
    data = {"To": to, "Body": text}
    if s["twilio_service"]:
        data["MessagingServiceSid"] = s["twilio_service"]
    else:
        data["From"] = s["twilio_from"]
    req = urlrequest.Request(url, data=parse.urlencode(data).encode("utf-8"), method="POST")
    token = b64encode(f"{s['twilio_sid']}:{s['twilio_token']}".encode("utf-8")).decode("ascii")
    req.add_header("Authorization", "Basic " + token)
    with urlrequest.urlopen(req, timeout=20) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    try:
        info = json.loads(body)
        return True, f"queued by Twilio ({info.get('status', 'ok')})"
    except ValueError:
        return True, "accepted by Twilio"


def _send_http(s: dict, to: str, text: str):
    def fill(template: str) -> str:
        return (
            template.replace("{to}", parse.quote(to, safe=""))
            .replace("{message}", parse.quote(text, safe=""))
        )

    url = fill(s["http_url"])
    if s["http_method"] == "POST":
        body = fill(s["http_body"] or "to={to}&message={message}").encode("utf-8")
        req = urlrequest.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    else:
        req = urlrequest.Request(url, method="GET")
    with urlrequest.urlopen(req, timeout=20) as resp:
        reply = resp.read().decode("utf-8", errors="replace")
    needed = s["http_success"]
    if needed and needed.lower() not in reply.lower():
        return False, f"gateway replied: {reply[:120].strip() or '(empty)'}"
    return True, "accepted by gateway"


def _send(s: dict, to: str, text: str):
    try:
        if s["provider"] == "twilio":
            return _send_twilio(s, to, text)
        return _send_http(s, to, text)
    except error.HTTPError as exc:
        return False, _read_error(exc)
    except (error.URLError, TimeoutError, OSError) as exc:
        return False, f"could not reach the gateway ({exc})"
    except Exception as exc:  # noqa: BLE001
        return False, f"unexpected error ({exc})"


def send_many(items: list, force: bool = False) -> dict:
    """Sends the `sms` text of each item to its `father_mobile`.

    Each item needs: student_id, tier, father_mobile, sms. Returns counts."""
    s = settings()
    out = {
        "mode": s["mode"], "sent": 0, "dry_run": 0, "failed": 0,
        "already_sent": 0, "no_number": 0, "held_back": 0, "errors": [],
    }
    if s["mode"] == "off":
        return out

    already = sent_lookup()
    entries, attempted = [], 0
    for a in items:
        key = (a["student_id"], a["tier"])
        if not force and key in already:
            out["already_sent"] += 1
            continue
        to = format_number(a.get("father_mobile"), s["number_format"])
        if not to:
            out["no_number"] += 1
            continue
        if attempted >= s["max_batch"]:
            out["held_back"] += 1
            continue
        attempted += 1

        if s["mode"] == "dry-run":
            status, detail = "dry-run", "test mode - nothing was really sent"
            out["dry_run"] += 1
        else:
            ok, detail = _send(s, to, a["sms"])
            status = "sent" if ok else "failed"
            out["sent" if ok else "failed"] += 1
            if not ok and len(out["errors"]) < 3 and detail not in out["errors"]:
                out["errors"].append(detail)
            time.sleep(0.3)  # be gentle with the gateway

        entries.append(
            {
                "student_id": a["student_id"],
                "tier": a["tier"],
                "to": _mask(to),
                "status": status,
                "detail": detail,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
    _append_log(entries)
    return out


def summary_message(result: dict):
    """(flash category, text) describing one send_many() result."""
    if result["mode"] == "off":
        return "warning", (
            "SMS sending is not set up yet. Copy data/sms.example.json to data/sms.json and fill in "
            "your SMS gateway details, then restart the app."
        )
    parts = []
    if result["sent"]:
        parts.append(f"{result['sent']} SMS sent")
    if result["dry_run"]:
        parts.append(f"{result['dry_run']} test-mode (not really sent)")
    if result["failed"]:
        parts.append(f"{result['failed']} failed")
    if result["already_sent"]:
        parts.append(f"{result['already_sent']} skipped (already sent)")
    if result["no_number"]:
        parts.append(f"{result['no_number']} skipped (no valid mobile number)")
    if result["held_back"]:
        parts.append(f"{result['held_back']} held back by the per-batch limit - send again for the rest")
    text = "; ".join(parts) or "Nothing to send."
    if result["errors"]:
        text += ". Problem: " + " | ".join(result["errors"])
    if result["failed"]:
        category = "danger"
    elif result["sent"]:
        category = "success"
    else:
        category = "info"
    return category, text + "."


# ---------------------------------------------------------------- status + schedule

def status() -> dict:
    s = settings()
    log = _read_log()
    return {
        "mode": s["mode"],
        "provider": s["provider"] or "none",
        "auto_send": s["auto_send"],
        "auto_hours": s["auto_hours"],
        "auto_running": _AUTO_STATE["on"],
        "auto_last_run": _AUTO_STATE["last_run"],
        "max_batch": s["max_batch"],
        "sent_total": sum(1 for e in log if e.get("status") == "sent"),
    }


def start_auto_send(get_items) -> bool:
    """Starts the background schedule when auto_send is on and a gateway (or
    dry-run) is set. `get_items()` must return the current list of items.
    Already-sent students are skipped, so each parent gets each kind of
    message once."""
    s = settings()
    if not s["auto_send"] or s["mode"] == "off" or _AUTO_STATE["on"]:
        return False

    def loop():
        time.sleep(20)  # let the server finish starting
        while True:
            try:
                result = send_many(get_items())
                _AUTO_STATE["last_result"] = result
            except Exception as exc:  # noqa: BLE001
                _AUTO_STATE["last_result"] = {"error": str(exc)}
            _AUTO_STATE["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            time.sleep(max(s["auto_hours"], 0.05) * 3600)

    _AUTO_STATE["on"] = True
    threading.Thread(target=loop, name="auto-sms", daemon=True).start()
    return True
