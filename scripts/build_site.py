"""Generate the standalone replay without shipping the raw logs."""

import json
from pathlib import Path

from benchmarks.timeline import timeline


def build():
    site = Path("site-build")
    site.mkdir(exist_ok=True)
    page = Path("site/replay.html").read_text(encoding="utf8")
    monitor = Path("gateway/status.html").read_text(encoding="utf8")
    css = monitor.split("<style>", 1)[1].split("</style>", 1)[0]
    page = page.replace("/*THEME*/", css).replace(
        "__DATA__", json.dumps(timeline(), separators=(",", ":"))
    )
    assert "fetch(" not in page and "__DATA__" not in page
    (site / "index.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    build()
