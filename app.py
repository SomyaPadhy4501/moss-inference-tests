import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import moss_tests as mt

PORT = int(os.getenv("PORT", "8000"))
PAGE = Path(__file__).parent / "index.html"
MODELS = [mt.MOSS_MODEL] + mt.OTHER_MODELS
LOCAL = ("localhost", "127.0.0.1")
busy = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send(self, event):
        try:
            self.wfile.write(f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()
        except OSError:
            pass

    def do_GET(self):
        if (self.headers.get("Host") or "").split(":")[0] not in LOCAL:
            return self.reply(403, "text/plain", b"forbidden")
        if self.path == "/":
            return self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
        if self.path == "/api/info":
            info = {"models": MODELS, "questions": [q for q, _ in mt.TESTS]}
            return self.reply(200, "application/json", json.dumps(info).encode())
        self.reply(404, "text/plain", b"not found")

    def do_POST(self):
        if ((self.headers.get("Host") or "").split(":")[0] not in LOCAL
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply(403, "text/plain", b"forbidden")
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/cafe":
            try:
                result = {"ok": True, "message": mt.make_cafe_index()}
            except Exception as e:
                result = {"ok": False, "message": f"{type(e).__name__}: {e}"}
            return self.reply(200, "application/json", json.dumps(result).encode())
        if self.path not in ("/api/chat", "/api/tests", "/api/scale"):
            return self.reply(404, "text/plain", b"not found")

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.path == "/api/chat":
            return self.chat(body)
        sizes = [s for s in body.get("sizes") or [] if s in mt.SIZES]
        if self.path == "/api/scale" and not sizes:
            return self.send({"type": "error", "message": "Pick at least one size."})
        if not busy.acquire(blocking=False):
            return self.send({"type": "error", "message": "A test is already running."})
        try:
            if self.path == "/api/tests":
                mt.run_tests(say=self.send)
            else:
                asyncio.run(mt.run_scale(sizes, say=self.send))
        except Exception as e:
            self.send({"type": "error", "message": f"{type(e).__name__}: {e}"})
        finally:
            busy.release()

    def chat(self, body):
        model, history = body.get("model"), body.get("messages") or [{"role": "user", "content": ""}]
        if model not in MODELS:
            return self.send({"type": "error", "message": f"Unknown model {model}"})
        use_data = bool(body.get("useData"))
        system = mt.RULES if use_data else "You are a helpful assistant. Keep answers short."
        r = mt.ask(history[-1]["content"], model=model,
                   headers={"X-Moss-Indexes": mt.CAFE_INDEX} if use_data else None,
                   messages=[{"role": "system", "content": system}] + history,
                   on_piece=lambda text: self.send({"type": "text", "text": text}))
        if not r["ok"]:
            return self.send({"type": "error", "message": r["error"]})
        self.send({"type": "done", **{k: r[k] for k in (
            "first_word_ms", "total_ms", "search_ms", "input_tokens", "output_tokens", "cost")}})


def main():
    mt.connect()
    print(f"Connected to Moss. A trip there and back takes about {mt.round_trip_ms()} ms.")
    print(f"Open http://localhost:{PORT}   (Ctrl+C to stop)")
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
