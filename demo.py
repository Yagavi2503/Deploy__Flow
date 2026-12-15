"""Exercise acceptance and revision rejection on a disposable local API."""
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from app import HTTPServer, Release


class QuietAPI(Release):
    def log_message(self, *args):
        pass


def run():
    os.environ["REVISION"] = "candidate"
    with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), QuietAPI) as api:
        threading.Thread(target=api.serve_forever, daemon=True).start()
        try:
            command = [sys.executable, str(Path(__file__).with_name("gate.py"))]
            db = ["--database", str(Path(tmp) / "demo.sqlite")]
            for rev, expected in [("candidate", 0), ("unexpected", 1)]:
                result = subprocess.run(command + ["verify", "--port", str(api.server_port),
                                                   "--revision", rev] + db)
                if result.returncode != expected:
                    raise RuntimeError(f"Unexpected gate result for {rev}")
            subprocess.run(command + ["history"] + db, check=True)
        finally:
            api.shutdown()


if __name__ == "__main__":
    run()
