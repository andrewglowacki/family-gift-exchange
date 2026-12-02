"""Local dev server: the real API logic with an in-memory store, emails printed to the console.
Standard library only, so it runs on any Python 3.10+ (Windows, macOS, Linux, WSL).

Two ways to run it:

  API only (UI from `npm run dev`, which proxies /api here):
    python3 backend/dev_server.py                 # API on http://localhost:8787
    cd frontend && npm run dev                    # UI on http://localhost:8000

  All-in-one (UI + API on one port, no Node needed at run time):
    cd frontend && npm run build:local            # build once (or after UI changes)
    python3 backend/dev_server.py --ui            # http://<this machine>:8000, all interfaces

Options: --demo loads sample families and prints links to try (the same links on every restart);
--nightly-every N runs the nightly checks every N seconds (they also run once after --demo loads); --port N; --ui [DIR] (default frontend/dist).
The setup password is "letmein" (INIT_PASSWORD to change). Links in emails and printed links use
APP_BASE_URL, which defaults to this machine's LAN address when --ui is given.

Nothing is persisted: restarting the server wipes all data. Emails are printed to the console.
"""

import argparse
import json
import logging
import os
import socket
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
sys.path.insert(0, HERE)

from app import App  # noqa: E402
from emails import LogMailer  # noqa: E402
from store import MemoryStore  # noqa: E402


def lan_address():
    """Best guess at this machine's address on the local network (no packets are sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # TEST-NET address: only picks the outgoing interface
            return s.getsockname()[0]
    except OSError:
        return "localhost"


class Server(ThreadingHTTPServer):
    """Refuses to share its port. (On Windows, Python's default SO_REUSEADDR lets a second copy bind the
    same port and silently split requests between two servers with different data.)"""

    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def demo_keys(seed="ho-ho-ho"):
    """Deterministic keys for demo data, so the demo links stay the same across restarts."""
    import base64
    import random

    import app as app_module

    rng = random.Random(seed)
    original = app_module.new_token
    app_module.new_token = lambda: base64.urlsafe_b64encode(rng.randbytes(24)).decode()
    return lambda: setattr(app_module, "new_token", original)


def make_handler(app, ui_dir):
    class Handler(SimpleHTTPRequestHandler):
        """POST (to / or /api/) = the API, like the Lambda Function URL. GET = the built UI, if serving it."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=ui_dir or HERE, **kwargs)

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("content-length") or 0)
            status, payload = app.handle(self.rfile.read(length).decode("utf-8") if length else "")
            data = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if not ui_dir:
                self.send_error(405, "API only: POST requests")
                return
            super().do_GET()

        do_HEAD = do_GET  # noqa: N815

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")  # always serve the latest build
            super().end_headers()

        def log_message(self, fmt, *args):
            if not ui_dir or self.command == "POST":  # keep the console readable when serving files
                super().log_message(fmt, *args)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="load sample families and print links")
    parser.add_argument("--ui", nargs="?", const=os.path.join(HERE, "..", "frontend", "dist"),
                        help="also serve the built UI from this folder (default frontend/dist)")
    parser.add_argument("--port", type=int, help="port (default 8000 with --ui, else 8787)")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (default: all interfaces)")
    parser.add_argument("--nightly-every", type=int, default=0, metavar="SECONDS",
                        help="run the nightly checks this often (default: off; in AWS they run nightly)")
    args = parser.parse_args()

    ui_dir = os.path.abspath(args.ui) if args.ui else None
    if ui_dir and not os.path.isfile(os.path.join(ui_dir, "index.html")):
        sys.exit(f"No built UI in {ui_dir}. Run `npm run build:local` in frontend/ first.")
    port = args.port or (8000 if ui_dir else int(os.environ.get("PORT", "8787")))
    default_base = f"http://{lan_address()}:{port}/" if ui_dir else "http://localhost:8000/"
    app = App(MemoryStore(), LogMailer(), os.environ.get("APP_BASE_URL", default_base),
              os.environ.get("INIT_PASSWORD", "letmein"))

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        server = Server((args.host, port), make_handler(app, ui_dir))
    except OSError as err:
        sys.exit(f"Port {port} is already in use ({err}). Is another copy of this server running?")
    what = "UI + API" if ui_dir else "API"
    print(f"Gift exchange dev {what} listening on {args.host}:{port} (setup password: {app.init_password})")
    if ui_dir:
        print(f"  This machine: http://localhost:{port}/    Other devices: {app.base_url}")
    if args.demo:
        from demo_data import seed

        logging.getLogger().setLevel(logging.WARNING)  # keep the sample emails out of the console
        ui = app.base_url
        print("\nDemo data loaded. Try these links:")
        print(f"  {'Landing page':55} {ui}")
        print(f"  {'Start a new exchange (hidden page)':55} {ui}#/elf-workshop")
        restore = demo_keys()  # same demo links on every restart
        links = seed(app, app.init_password)
        restore()  # anything created from now on gets normal random keys
        for label, path in links:
            print(f"  {label:55} {ui}{path}")
        logging.getLogger().setLevel(logging.INFO)
        print("\nRunning the daily 7 am job once: list-change summaries and double-claim alerts"
              " (printed, not sent):", flush=True)
        time.sleep(1.1)  # the job only picks up changes saved before the current second
        app.nightly_checks()
    if args.nightly_every > 0:
        import threading

        def nightly_loop():
            while True:
                time.sleep(args.nightly_every)
                app.nightly_checks()

        threading.Thread(target=nightly_loop, daemon=True).start()
        print(f"Nightly checks will run every {args.nightly_every} seconds.")
    print(flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
