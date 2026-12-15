"""Verify the built artifact, not merely that a build command exited successfully."""
import hashlib
import json
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
from build_site import ROOT, DIST, app_sources, danger_html, scoreboard_html, source_files, web_sources, sha


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []
        self.ids = set()
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for key in ("href", "src"):
            if key in attrs:
                self.urls.append(attrs[key])


def verify():
    manifest = json.loads((DIST / "build-manifest.json").read_text())
    failures = []
    for name, digest in manifest["app_files"].items():
        path = DIST / "app_files" / name
        if not path.exists() or sha(path) != digest or sha(ROOT / name) != digest:
            failures.append(f"Stale app file: {name}")
    expected_files = {p.relative_to(ROOT).as_posix() for p in app_sources()}
    if set(manifest["app_files"]) != expected_files:
        failures.append("App manifest differs from source allowlist")
    deployed_files = {p.relative_to(DIST / "app_files").as_posix() for p in (DIST / "app_files").rglob("*") if p.is_file()}
    if deployed_files != expected_files:
        failures.append("Unexpected or missing app_files content")
    lock = json.loads((ROOT / "scripts/runtime-lock.json").read_text())
    expected_public = set(lock["files"]) | {p.name for p in web_sources()} | {".nojekyll", "macgyver-source.zip", "danger.html", "scoreboard.html"}
    expected_dist = expected_public | {"build-manifest.json"} | {"app_files/" + name for name in expected_files}
    actual_dist = {p.relative_to(DIST).as_posix() for p in DIST.rglob("*") if p.is_file()}
    if actual_dist != expected_dist:
        failures.append(f"Unexpected/missing deployment files: extra={sorted(actual_dist - expected_dist)}, missing={sorted(expected_dist - actual_dist)}")
    if set(manifest["public_files"]) != expected_public:
        failures.append("Public manifest differs from approved deployment allowlist")
    for name, digest in {**manifest["public_files"], **lock["files"]}.items():
        path = DIST / name
        if not path.exists() or sha(path) != digest:
            failures.append(f"Asset integrity mismatch: {name}")
    parsers = {}
    for path in DIST.glob("*.html"):
        parser = Links()
        parser.feed(path.read_text())
        parsers[path.resolve()] = parser
    for path, parser in parsers.items():
        for url in parser.urls:
            parsed = urlsplit(url)
            if parsed.scheme or parsed.netloc:
                continue
            target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            if not target.is_relative_to(DIST.resolve()) or not target.is_file():
                failures.append(f"Broken local link: {path.name} -> {url}")
            elif parsed.fragment and target in parsers and parsed.fragment not in parsers[target].ids:
                failures.append(f"Missing anchor: {path.name} -> {url}")
    danger = (DIST / "danger.html").read_text(encoding="utf-8") if (DIST / "danger.html").exists() else ""
    if danger != danger_html():
        failures.append("danger.html differs from the current stop cards and evidence")
    if not (DIST / "scoreboard.html").exists() or (DIST / "scoreboard.html").read_text(encoding="utf-8") != scoreboard_html():
        failures.append("scoreboard.html differs from the logged results")
    if "<script" in danger.lower():
        failures.append("danger.html must work without scripts")
    for page in ("index.html", "app.html"):
        if 'href="danger.html"' not in (DIST / page).read_text() and 'href="./danger.html"' not in (DIST / page).read_text():
            failures.append(f"{page} does not link to danger.html")
    app = (DIST / "app.html").read_text()
    if "__APP_FILES__" in app or '"browser.gatherUsageStats":false' not in app:
        failures.append("Unexpanded loader or usage telemetry not disabled")
    mounts = re.findall(r'"url": "\./app_files/([^"?]+)\?v=([a-f0-9]{16})"', app)
    if {name for name, version in mounts} != expected_files or len(mounts) != len(expected_files):
        failures.append("Versioned browser mount differs from source allowlist")
    for name, version in mounts:
        if name not in expected_files or sha(ROOT / name)[:16] != version:
            failures.append(f"Browser mount cache version differs from source: {name}")
    with zipfile.ZipFile(DIST / "macgyver-source.zip") as z:
        names = z.namelist()
        expected_source = {f"macgyver-bot/{p.relative_to(ROOT).as_posix()}": p for p in source_files()}
        if set(names) != set(expected_source) or len(names) != len(expected_source):
            failures.append("Source archive members differ from source allowlist")
        for name, path in expected_source.items():
            if name not in names or z.read(name) != path.read_bytes():
                failures.append(f"Stale or missing source archive member: {name}")
        forbidden = ("/state/", "/logs/", "/.git/", "/node_modules/", "/tmp_state/", "/tmp_probe/", "chat-export", "Pasted text")
        if any(any(part in name for part in forbidden) for name in names):
            failures.append("Source archive contains excluded runtime/private content")
        if z.testzip() is not None:
            failures.append("Source archive failed CRC check")
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"PASS: {len(expected_files)} source files match deployed copies; {len(lock['files'])} pinned runtime assets; local links, mount, manifest and sanitized source archive verified")


if __name__ == "__main__":
    verify()
