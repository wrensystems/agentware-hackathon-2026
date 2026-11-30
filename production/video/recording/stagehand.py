"""Recording helper: on GET /drop/<n>, copy demo source <n> into a habitat's inbox. Nothing else.

Usage: python stagehand.py <habitat home> <repo root> [port]
The file is one of the repository's own demo sources; the habitat's inbox watcher does everything after that.
"""
import shutil
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

home, repo = Path(sys.argv[1]), Path(sys.argv[2])
port = int(sys.argv[3]) if len(sys.argv) > 3 else 8799
sources = sorted((repo / "src" / "habitat" / "world" / "demo_sources" / "researcher").iterdir())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        parts = self.path.strip("/").split("/")
        body = b"unknown"
        if len(parts) == 2 and parts[0] == "drop" and parts[1].isdigit() and 1 <= int(parts[1]) <= len(sources):
            src = sources[int(parts[1]) - 1]
            inbox = home / "inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, inbox / src.name)
            body = f"dropped {src.name}".encode()
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


print("stagehand on", port, [s.name for s in sources], flush=True)
HTTPServer(("127.0.0.1", port), Handler).serve_forever()
