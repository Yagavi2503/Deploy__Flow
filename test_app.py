from app import HTTPServer, Release
import json
import threading
import unittest
from urllib.request import urlopen
from urllib.error import HTTPError
from unittest.mock import patch


class TestRelease(unittest.TestCase):
    @patch.dict('os.environ', REVISION='test123')
    def test_routes(self):
        with HTTPServer(('127.0.0.1', 0), Release) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                for route in ('/', '/health'):
                    with urlopen(base + route, timeout=3) as response:
                        self.assertEqual(json.load(response), dict(status='ok', release='test123'))
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + '/missing', timeout=3)
                self.assertEqual(error.exception.code, 404)
            finally:
                server.shutdown()
                thread.join()
