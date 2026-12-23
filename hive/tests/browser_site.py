"""A made-up website on this PC for the browser tests: a harbour office's records. Nothing here is a real site.

  site = browser_site.start()      ->  site.url ("http://127.0.0.1:<port>"), site.port, site.hits (path -> count)
  site.stop()

Pages: /  /ships  /ship/larkspur  /search?q=  /tides (its text is put there by a script)  /long  /broken (HTTP 502)
/gone/<n> (HTTP 404)  /away (sends the browser to the same server under the name "localhost")  /elsewhere
/setcookie  /cookie
"""
import base64
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TIDES = base64.b64encode(b"High water at 04:17 and 16:42").decode()


def page(title, body):
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title></head><body>{body}</body></html>"


class Site:
    def __init__(self):
        self.hits = {}
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, code, html, headers=()):
                data = html.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                for name, value in headers:
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                parts = urllib.parse.urlsplit(self.path)
                path = parts.path
                site.hits[path] = site.hits.get(path, 0) + 1
                if path == "/":
                    return self.send(200, page("Harbour Records", (
                        "<h1>Harbour Records</h1><p>The harbour office keeps a record of every ship that has berthed here.</p>"
                        "<p><a href='/ships'>List of ships</a></p>"
                        "<form action='/search'><input name='q' placeholder='Search the records'><button>Search</button></form>"
                        "<p><a href='/away'>Partner site</a></p>")))
                if path == "/ships":
                    return self.send(200, page("Ships", "<h1>Ships</h1><ul><li><a href='/ship/larkspur'>Larkspur</a>, a ketch</li>"
                                                        "<li>Marigold, a drifter</li></ul>"))
                if path == "/ship/larkspur":
                    return self.send(200, page("Larkspur", "<h1>Larkspur</h1><p>Larkspur was built in 1931 at Port Seton.</p>"))
                if path == "/search":
                    words = urllib.parse.parse_qs(parts.query).get("q", [""])[0]
                    found = "Larkspur, a ketch built in 1931." if "lark" in words.lower() else "Nothing found."
                    return self.send(200, page("Search results", f"<h1>Results for {words}</h1><p>{found}</p>"))
                if path == "/tides":
                    return self.send(200, page("Tide table", (
                        "<h1>Tide table</h1><div id='t'></div>"
                        f"<script>setTimeout(function () {{ document.getElementById('t').textContent = atob('{TIDES}'); }}, 60);</script>")))
                if path == "/long":
                    body = "<h1>Every berth</h1>" + "".join(
                        f"<p>Berth {n}: <a href='/ship/larkspur?berth={n}'>record number {n} of the harbour ledger</a>. "
                        "Entered by the clerk on duty and countersigned by the harbour master.</p>" for n in range(1, 301))
                    return self.send(200, page("Every berth", body))
                if path == "/broken":
                    return self.send(502, page("502 Bad Gateway", "<h1>Bad Gateway</h1>"))
                if path.startswith("/gone/"):
                    return self.send(404, page("Not found", "<h1>Not found</h1>"))
                if path == "/away":
                    return self.send(302, "", [("Location", f"http://localhost:{site.port}/elsewhere")])
                if path == "/elsewhere":
                    return self.send(200, page("Elsewhere", "<p>You are on another site now.</p>"))
                if path == "/setcookie":
                    return self.send(200, page("Cookie set", "<p>A cookie was set.</p>"), [("Set-Cookie", "who=agent-one; Path=/")])
                if path == "/cookie":
                    return self.send(200, page("Cookie", f"<p>Cookie header: {self.headers.get('Cookie') or 'none'}</p>"))
                return self.send(404, page("Not found", "<h1>Not found</h1>"))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def start():
    return Site()
