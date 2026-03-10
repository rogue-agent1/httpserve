#!/usr/bin/env python3
"""httpserve - Zero-config static file server with extras.

One file. Zero deps. Serves files.

Usage:
  httpserve.py                          → serve current dir on :8000
  httpserve.py -p 3000                  → custom port
  httpserve.py -d ./dist                → serve specific directory
  httpserve.py --cors                   → enable CORS headers
  httpserve.py --auth admin:secret      → basic auth
  httpserve.py --upload                 → enable file upload (POST)
  httpserve.py --no-list                → disable directory listing
"""

import argparse
import base64
import html
import mimetypes
import os
import sys
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime


class StaticHandler(BaseHTTPRequestHandler):
    root = "."
    cors = False
    auth = None
    upload = False
    listing = True
    quiet = False

    def log_message(self, format, *args):
        if not self.quiet:
            super().log_message(format, *args)

    def check_auth(self):
        if not self.auth:
            return True
        header = self.headers.get("Authorization", "")
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[6:]).decode()
                if decoded == self.auth:
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="httpserve"')
        self.end_headers()
        return False

    def add_cors(self):
        if self.cors:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")

    def do_OPTIONS(self):
        self.send_response(200)
        self.add_cors()
        self.end_headers()

    def do_GET(self):
        if not self.check_auth():
            return

        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path).lstrip("/")
        full = os.path.normpath(os.path.join(self.root, path))

        # Security: prevent path traversal
        if not os.path.abspath(full).startswith(os.path.abspath(self.root)):
            self.send_error(403, "Forbidden")
            return

        if os.path.isfile(full):
            self.serve_file(full)
        elif os.path.isdir(full):
            # Check for index.html
            index = os.path.join(full, "index.html")
            if os.path.isfile(index):
                self.serve_file(index)
            elif self.listing:
                self.serve_listing(full, parsed.path)
            else:
                self.send_error(403, "Directory listing disabled")
        else:
            self.send_error(404, "Not Found")

    def serve_file(self, path):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            self.send_error(500, "Cannot read file")
            return

        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", len(data))
        self.add_cors()
        self.end_headers()
        self.wfile.write(data)

    def serve_listing(self, dirpath, urlpath):
        entries = []
        try:
            items = sorted(os.listdir(dirpath))
        except OSError:
            self.send_error(500, "Cannot list directory")
            return

        if urlpath != "/":
            entries.append(('<a href="../">../</a>', "", ""))

        for name in items:
            full = os.path.join(dirpath, name)
            href = urllib.parse.quote(name)
            if os.path.isdir(full):
                entries.append((f'<a href="{href}/">{html.escape(name)}/</a>', "", ""))
            else:
                try:
                    stat = os.stat(full)
                    size = format_size(stat.st_size)
                    mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                except OSError:
                    size, mtime = "?", "?"
                entries.append((f'<a href="{href}">{html.escape(name)}</a>', size, mtime))

        body = f"""<!DOCTYPE html>
<html><head><title>Index of {html.escape(urlpath)}</title>
<style>body{{font-family:monospace;margin:2em}}a{{text-decoration:none}}
table{{border-collapse:collapse}}td{{padding:2px 16px}}tr:hover{{background:#f0f0f0}}</style>
</head><body><h2>Index of {html.escape(urlpath)}</h2><table>
<tr><th>Name</th><th>Size</th><th>Modified</th></tr>"""
        for name_html, size, mtime in entries:
            body += f"<tr><td>{name_html}</td><td>{size}</td><td>{mtime}</td></tr>\n"
        body += "</table></body></html>"

        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(data))
        self.add_cors()
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self.upload:
            self.send_error(405, "Upload not enabled")
            return
        if not self.check_auth():
            return

        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            self.send_error(400, "No data")
            return

        # Simple file upload: POST /filename
        path = urllib.parse.unquote(self.path).lstrip("/")
        if not path:
            self.send_error(400, "No filename in URL")
            return

        full = os.path.normpath(os.path.join(self.root, path))
        if not os.path.abspath(full).startswith(os.path.abspath(self.root)):
            self.send_error(403)
            return

        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        data = self.rfile.read(length)
        with open(full, "wb") as f:
            f.write(data)

        self.send_response(201)
        self.add_cors()
        self.end_headers()
        self.wfile.write(f"Uploaded {len(data)} bytes to {path}\n".encode())


def format_size(size):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.0f}{unit}" if unit == 'B' else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def main():
    parser = argparse.ArgumentParser(description="Static file server")
    parser.add_argument("-d", "--dir", default=".", help="Directory to serve")
    parser.add_argument("-p", "--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--cors", action="store_true", help="Enable CORS")
    parser.add_argument("--auth", help="Basic auth (user:pass)")
    parser.add_argument("--upload", action="store_true", help="Enable POST upload")
    parser.add_argument("--no-list", action="store_true", help="Disable directory listing")
    parser.add_argument("-q", "--quiet", action="store_true")

    args = parser.parse_args()

    StaticHandler.root = os.path.abspath(args.dir)
    StaticHandler.cors = args.cors
    StaticHandler.auth = args.auth
    StaticHandler.upload = args.upload
    StaticHandler.listing = not args.no_list
    StaticHandler.quiet = args.quiet

    server = HTTPServer((args.host, args.port), StaticHandler)
    print(f"Serving {StaticHandler.root} on http://{args.host}:{args.port}", file=sys.stderr)
    if args.cors:
        print("  CORS enabled", file=sys.stderr)
    if args.auth:
        print("  Basic auth enabled", file=sys.stderr)
    if args.upload:
        print("  Upload enabled (POST /filename)", file=sys.stderr)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
