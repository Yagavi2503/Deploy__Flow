"""Serve the release identifier embedded in the container image."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


class Release(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ('/', '/health'):
            return self.send_error(404)
        data = json.dumps({'status': 'ok', 'release': os.getenv('REVISION', 'local')}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    HTTPServer(('0.0.0.0', 8080), Release).serve_forever()
