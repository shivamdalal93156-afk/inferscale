"""Convenience launcher for a local demonstration."""

import time
import webbrowser

from cluster import Cluster

if __name__ == "__main__":
    try:
        with Cluster().running() as c:
            print("Worker monitor", c.base + "/admin/workers")
            print("API docs", c.base + "/docs")
            print("Local authorization header (keep private): Bearer", c.key)
            print("Press Ctrl+C in this window to stop.")
            webbrowser.open(c.base + "/admin/workers")
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
