
"""
QR delivery website.

Each box gets a QR code that opens its delivery webpage.
The page changes with the delivery's state:

    ready      -> shows the QR and a Start button         (worker at pickup)
    recording  -> shows a Stop button                     (recipient at delivery)
    finished   -> shows the grade, lifeline, event log and the CSV

The laptop running this server is the gateway: it holds the Bluetooth/USB link to the
board and sends START / STOP and downloads the log, using the logger_app code.
Phones only need a browser on the same Wi-Fi.

Run with (from the project root):

    python -m analysis.qr_service serve --serial /dev/cu.HC-05
    python -m analysis.qr_service serve                 (demo: no board)

Then open http://<laptop-ip>:8000 and press "New delivery".
Old commands still work:

    python -m analysis.qr_service new --base http://192.168.0.12:8000
    python -m analysis.qr_service attach <id> <raw_log.csv>
"""

import argparse
import html
import json
import os
import secrets
import socket
import sys
import threading
import time

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import segno

from analysis import report


REGISTRY = os.path.join("analysis", "deliveries.json")
QR_DIR = os.path.join("analysis", "qr")
LOG_FOLDER = os.path.join("logger_app", "data")

# Only one request may talk to the board at a time.
board_lock = threading.Lock()

# Shared look for every page (light and dark mode, phone friendly).
CSS = """
:root{--bg:#f4f5f7;--card:#fff;--text:#1b1b1b;--muted:#6b7280;--line:#e5e7eb;
--accent:#1d4e89;--red:#c62828;--green:#2e7d32;--amber:#b26a00}
@media (prefers-color-scheme:dark){:root{--bg:#111418;--card:#1b1f25;--text:#ececec;
--muted:#9aa3ad;--line:#2b3139;--accent:#5b9bf0}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,sans-serif}
main{max-width:560px;margin:0 auto;padding:16px}
h1{font-size:26px;margin:20px 0 4px} h2{font-size:20px;margin:0 0 4px}
a{color:var(--accent)} .muted{color:var(--muted);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin:14px 0}
.btn{display:block;width:100%;font-size:18px;font-weight:600;padding:15px;border:0;
border-radius:12px;color:#fff;background:var(--accent);cursor:pointer;margin-top:14px}
.btn.stop{background:var(--red)} .btn.ghost{background:transparent;color:var(--accent);border:1px solid var(--line)}
.btn:disabled{opacity:.6}
input{width:100%;font-size:18px;padding:13px;border:1px solid var(--line);
border-radius:12px;background:var(--bg);color:var(--text)}
.pill{display:inline-block;padding:3px 10px;border-radius:99px;font-size:13px;
font-weight:600;color:#fff;background:var(--muted)}
.pill.ready{background:var(--accent)} .pill.recording{background:var(--red)}
.pill.stopped{background:var(--amber)} .pill.finished{background:var(--green)}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;
padding:12px 0;border-bottom:1px solid var(--line);text-decoration:none;color:var(--text)}
.row:last-child{border:0}
.steps{display:flex;gap:6px;margin:14px 0}
.steps div{flex:1;text-align:center;font-size:13px;padding:8px 4px;border-radius:8px;
background:var(--line);color:var(--muted)}
.steps .done{background:var(--green);color:#fff} .steps .now{background:var(--accent);color:#fff;font-weight:600}
.qr{text-align:center} .qr img{width:230px;max-width:80%;background:#fff;padding:10px;
border-radius:12px;border:1px solid var(--line)}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--red);
animation:pulse 1.2s infinite}
@keyframes pulse{50%{opacity:.25}}
@media print{body{background:#fff} .noprint{display:none} .card{border:0}}
"""

# Stops double presses and shows that something is happening (Bluetooth takes a few seconds).
WAIT = ("onsubmit=\"var b=this.querySelector('button');"
        "b.disabled=true;b.textContent='Please wait...'\"")


def page(title, body):
    """Wrap page content in the shared layout."""

    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
        f"<body><main>{body}</main></body></html>"
    )


def site_address(host):
    """Web address that phones can open, e.g. http://192.168.0.12:8000.

    If the page was opened as localhost, a phone could not reach that address,
    so it is replaced by this computer's address on the Wi-Fi.
    """

    host = host or "localhost"
    name, _, port = host.partition(":")

    if name in ("localhost", "127.0.0.1"):
        # Connecting a UDP socket sends nothing; it only shows which address would be used.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect(("8.8.8.8", 80))
                name = probe.getsockname()[0]
            except OSError:
                pass

        host = name + (":" + port if port else "")

    return "http://" + host


def pill(status):
    """Small coloured label showing a delivery's state."""

    return f"<span class='pill {status}'>{status}</span>"


def steps(status):
    """Progress bar: Ready, Recording, Report."""

    position = {"ready": 0, "recording": 1, "stopped": 2, "finished": 3}[status]
    boxes = ""

    for number, name in enumerate(["1 Ready", "2 Recording", "3 Report"]):
        css = "done" if number < position else "now" if number == position else ""
        boxes += f"<div class='{css}'>{name}</div>"

    return f"<div class='steps noprint'>{boxes}</div>"


def now():
    """Current time as text."""

    return time.strftime("%Y-%m-%d %H:%M:%S")


def load_registry():
    """Load saved delivery information."""

    if os.path.exists(REGISTRY):
        with open(REGISTRY, "r", encoding="utf-8") as file:
            return json.load(file)

    return {}


def save_registry(registry):
    """Save delivery information to a JSON file."""

    with open(REGISTRY, "w", encoding="utf-8") as file:
        json.dump(registry, file, indent=1)


def update_delivery(delivery_id, **changes):
    """Change fields of one delivery and save."""

    registry = load_registry()
    registry[delivery_id].update(changes)
    save_registry(registry)


def new_delivery(base_url, csv_path=None, label=""):
    """Create a delivery and generate its QR code."""

    registry = load_registry()
    delivery_id = secrets.token_urlsafe(6)

    registry[delivery_id] = {
        "label": label,
        "created": now(),
        "status": "ready",
        "csv": None,
        "started_at": None,
        "stopped_at": None
    }

    save_registry(registry)

    if csv_path:
        attach(delivery_id, csv_path)

    os.makedirs(QR_DIR, exist_ok=True)

    qr_path = os.path.join(QR_DIR, f"{delivery_id}.png")
    delivery_url = f"{base_url.rstrip('/')}/d/{delivery_id}"

    qr = segno.make(delivery_url, error="m")
    qr.save(qr_path, scale=10, border=3)

    return delivery_id, qr_path


def attach(delivery_id, csv_path):
    """Attach a CSV file to an existing delivery."""

    registry = load_registry()

    if delivery_id not in registry:
        raise KeyError(delivery_id)

    registry[delivery_id]["csv"] = csv_path
    registry[delivery_id]["status"] = "finished"

    if not registry[delivery_id]["stopped_at"]:
        registry[delivery_id]["stopped_at"] = now()

    save_registry(registry)


def run_on_board(serial_port, action):
    """Connect to the board, start or stop the recording, then disconnect.

    action "start": starts a new recording, returns None.
    action "stop":  stops, downloads and saves the log, returns the raw CSV path.
    With no serial port (demo mode) nothing is sent and None is returned.
    """

    if not serial_port:
        return None

    # The logger app's own code does the serial protocol and checks the download.
    sys.path.insert(0, "logger_app")
    from sensor_logger import open_port, Receiver, RecordingSession

    with board_lock:
        port = open_port(serial_port)

        try:
            session = RecordingSession(Receiver(port, LOG_FOLDER))

            if action == "start":
                session.start()
                return None

            result = session.stop_save()
            return result["원본"]

        finally:
            port.close()


def home_page(registry):
    """Page listing all deliveries, with a form to create a new one."""

    rows = ""

    for delivery_id, entry in reversed(list(registry.items())):
        name = html.escape(entry["label"] or f"Delivery {delivery_id}")

        rows += (
            f"<a class=row href='/d/{delivery_id}'>"
            f"<span><b>{name}</b><br><span class=muted>{entry['created']}</span></span>"
            f"{pill(entry['status'])}</a>"
        )

    if not rows:
        rows = "<p class=muted>No deliveries yet. Create the first one above.</p>"

    return page("Package deliveries", (
        "<h1>Package deliveries</h1>"
        "<p class=muted>Create a delivery, stick its QR on the package, record, and view the handling report.</p>"
        "<form class=card method=post action=/new>"
        "<h2>New delivery</h2>"
        "<p class=muted>Give it a name so you can find it later (optional).</p>"
        "<input name=label placeholder='e.g. Box 7 to Seoul'>"
        "<button class=btn>Create delivery and QR</button></form>"
        f"<div class=card><h2>Deliveries</h2>{rows}</div>"
    ))


def make_handler(serial_port):
    """Create the handler for webpage requests."""

    class Handler(BaseHTTPRequestHandler):

        def _send(self, code, body, content_type="text/html; charset=utf-8"):
            """Send a response to the browser."""

            if isinstance(body, str):
                data = body.encode()
            else:
                data = body

            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, path):
            """Send the browser to another page."""

            self.send_response(303)
            self.send_header("Location", path)
            self.end_headers()

        def _delivery(self):
            """Find the delivery requested in the URL."""

            parts = self.path.strip("/").split("/")

            if len(parts) < 2 or parts[0] != "d":
                return None, None, parts

            delivery_id = parts[1]
            registry = load_registry()
            entry = registry.get(delivery_id)

            return delivery_id, entry, parts

        def do_GET(self):
            """Handle requests to open a page."""

            # Home page
            if self.path == "/":
                return self._send(200, home_page(load_registry()))

            # QR image
            if self.path.startswith("/qr/") and self.path.endswith(".png"):
                name = os.path.basename(self.path)
                qr_path = os.path.join(QR_DIR, name)

                if not os.path.exists(qr_path):
                    return self._send(404, "No such QR")

                with open(qr_path, "rb") as file:
                    return self._send(200, file.read(), "image/png")

            delivery_id, entry, parts = self._delivery()

            if entry is None:
                return self._send(404, "Unknown delivery")

            # Allow users to download the original CSV
            if len(parts) == 3 and parts[2] == "log.csv" and entry["csv"]:
                with open(entry["csv"], "rb") as file:
                    csv_data = file.read()

                return self._send(200, csv_data, "text/csv")

            name = html.escape(entry["label"] or f"Delivery {delivery_id}")
            top = f"<h1>{name}</h1><p class=muted>ID {html.escape(delivery_id)} {pill(entry['status'])}</p>"
            top += steps(entry["status"])

            # Ready: show the QR and a start button
            if entry["status"] == "ready":
                link = f"{site_address(self.headers.get('Host'))}/d/{delivery_id}"

                page_html = page(name, (
                    f"{top}"
                    "<div class='card qr'>"
                    f"<img src=/qr/{delivery_id}.png alt='QR code'>"
                    f"<p class=muted>{html.escape(link)}</p>"
                    "<p>Stick this QR on the package.</p>"
                    "<button class='btn ghost noprint' onclick='window.print()'>Print QR</button></div>"
                    f"<form class=noprint method=post action=/d/{delivery_id}/start {WAIT}>"
                    "<p class=muted>When the box is packed and closed, start recording. "
                    "Keep it near this computer.</p>"
                    "<button class=btn>Start recording</button></form>"
                    "<p class=noprint><a href=/>All deliveries</a></p>"
                ))

                return self._send(200, page_html)

            # Recording: show a stop button
            if entry["status"] == "recording":
                since = html.escape(entry.get("started_at") or entry["created"])

                page_html = page(name, (
                    f"{top}"
                    "<div class=card>"
                    f"<h2><span class=dot></span> Recording</h2>"
                    f"<p class=muted>Since {since}. The box is logging handling events.</p></div>"
                    f"<form method=post action=/d/{delivery_id}/stop {WAIT}>"
                    "<p class=muted>When the package is delivered, bring the box near this computer and stop. "
                    "This can take up to a minute while the log downloads.</p>"
                    "<button class='btn stop'>Stop recording and view report</button></form>"
                ))

                return self._send(200, page_html)

            # Stopped without a log (demo mode, or the download failed)
            if not entry["csv"]:
                stopped = html.escape(entry["stopped_at"] or "")

                page_html = page(name, (
                    f"{top}"
                    "<div class=card>"
                    f"<h2>Recording stopped</h2><p class=muted>{stopped}</p>"
                    "<p>The log has not been attached yet. Download it with the logger app, then run:</p>"
                    f"<p><code>python -m analysis.qr_service attach {html.escape(delivery_id)} FILE</code></p></div>"
                    "<p><a href=/>All deliveries</a></p>"
                ))

                return self._send(200, page_html)

            # Finished: analyse the completed delivery
            result = report.analyse(entry["csv"])

            actions = (
                f"<p><a href='/d/{delivery_id}/log.csv'>"
                "Download raw log (CSV)</a> &middot; <a href=/>All deliveries</a></p>"
            )

            report_html = report.render_html(
                result,
                title=f"Delivery {delivery_id} {entry['label']}".strip(),
                actions_html=actions
            )

            return self._send(200, report_html)

        def do_POST(self):
            """Handle the New, Start and Stop buttons."""

            # New delivery (form field "label")
            if self.path == "/new":
                size = int(self.headers.get("Content-Length", 0))
                form = self.rfile.read(size).decode()
                label = form.split("label=", 1)[-1].split("&")[0].replace("+", " ")

                base_url = site_address(self.headers.get("Host"))
                delivery_id, _ = new_delivery(base_url, label=label)

                return self._redirect(f"/d/{delivery_id}")

            delivery_id, entry, parts = self._delivery()

            if entry is None or parts[-1] not in ("start", "stop"):
                return self._send(404, "Not found")

            try:
                if parts[-1] == "start" and entry["status"] == "ready":
                    run_on_board(serial_port, "start")
                    update_delivery(delivery_id, status="recording", started_at=now())

                elif parts[-1] == "stop" and entry["status"] == "recording":
                    csv_path = run_on_board(serial_port, "stop")
                    update_delivery(delivery_id, status="stopped", stopped_at=now())

                    if csv_path:
                        attach(delivery_id, csv_path)

            except Exception as error:
                message = html.escape(str(error))
                return self._send(502, page("Board error", (
                    "<h1>Could not reach the board</h1>"
                    f"<div class=card><p>{message}</p>"
                    "<p class=muted>Check that the box is on and near this computer, "
                    "the logger app is closed, and the port name is right.</p></div>"
                    f"<a href=/d/{delivery_id}>Back to the delivery</a>"
                )))

            return self._redirect(f"/d/{delivery_id}")

        def log_message(self, *args):
            """Disable default server messages."""
            pass

    return Handler


def main():
    """Handle the commands entered in the terminal."""

    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest="cmd", required=True)

    # Command for creating a new delivery
    new_parser = subparsers.add_parser("new")
    new_parser.add_argument("--base", required=True, help="e.g. http://192.168.0.12:8000")
    new_parser.add_argument("--csv")
    new_parser.add_argument("--label", default="")

    # Command for attaching a CSV file
    attach_parser = subparsers.add_parser("attach")
    attach_parser.add_argument("id")
    attach_parser.add_argument("csv")

    # Command for starting the web server
    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--serial", help="board port, e.g. /dev/cu.HC-05")

    args = parser.parse_args()

    if args.cmd == "new":
        delivery_id, qr_path = new_delivery(args.base, args.csv, args.label)
        print(f"delivery {delivery_id}\nQR image: {qr_path}")

    elif args.cmd == "attach":
        attach(args.id, args.csv)
        print("attached")

    elif args.cmd == "serve":
        print(f"serving on 0.0.0.0:{args.port}")

        server = ThreadingHTTPServer(
            ("0.0.0.0", args.port),
            make_handler(args.serial)
        )

        server.serve_forever()


if __name__ == "__main__":
    main()
