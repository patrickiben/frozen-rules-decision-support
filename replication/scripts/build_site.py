"""Build the public site from an explicit source allowlist; retain pinned runtime."""
import hashlib
import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
UNSOURCED_LABEL = "Written for this app, not quoted from an official source."
sys.path.insert(0, str(ROOT))
from macgyver.evidence import EvidenceLedger


def app_sources():
    paths = [ROOT / "app.py", ROOT / ".streamlit/config.toml"]
    for directory, pattern in [("macgyver", "*.py"), ("macgyver/solvers", "*.py"), ("config", "*.json"), ("config", "*.sha256"), ("config", "*.yaml"), ("knowledge", "*.json")]:
        paths += sorted(p for p in (ROOT / directory).glob(pattern) if p.name != "grading_thresholds.json")  # Held back with the dropped study.
    return sorted(set(paths))



def web_sources():
    return [ROOT / "web" / name for name in ("index.html", "app.html", "evaluation.html", "style.css")]


def danger_html():
    """The stop cards as one page with no script, so nobody waits for Python in an emergency."""
    knowledge = ROOT / "knowledge"
    load = lambda name: json.loads((knowledge / name).read_text(encoding="utf-8"))
    cards, ledger = load("stop_cards.json"), EvidenceLedger(load("evidence_sources.json"), load("evidence_claims.json"))
    plain = lambda text: re.sub(r"[^a-z0-9]+", "", text.lower())
    esc = html.escape
    jump, body = [], []
    for card_id, card in cards.items():
        jump.append(f'<a href="#{esc(card_id)}">{esc(card.get("short") or card["title"].split(":")[0])}</a>')
        steps = []
        for step in card["steps"]:
            notes = []
            for claim in step.get("claims", []):
                record = ledger.inspect(claim)
                source = record.get("source") or {}
                if not (record.get("qualified") and record.get("quote") and urlparse(source.get("url", "")).scheme == "https"):
                    continue
                link = f'<a href="{esc(source["url"])}">{esc(source.get("publisher", "Source"))}</a>'
                if plain(record["quote"]) in plain(step["text"]):
                    notes.append(f"<p class=\"quote\">Source: {link}, in its own words.</p>")
                else:
                    notes.append(f"<p class=\"quote\">{link}: “{esc(record['quote'])}”</p>")
            steps.append(f"<li><p>{esc(step['text'])}</p>{''.join(notes) or f'<p class=quote>{UNSOURCED_LABEL}</p>'}</li>")
        body.append(f'<article class="card danger-card" id="{esc(card_id)}"><h2>{esc(card["title"])}</h2><p class="danger-lead">{esc(card["lead"])}</p><ol>{"".join(steps)}</ol></article>')
    version = json.loads((ROOT / "package.json").read_text())["version"]
    return ('<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
            '<meta name="description" content="MacGyver Bot danger steps: what official sources say to do first, on one page that loads at once."><title>MacGyver Bot · Danger steps</title><link rel="icon" href="data:,"><link rel="stylesheet" href="style.css"></head>\n'
            '<body><a class="skip" href="#main">Skip to content</a>\n<header class="wrap topbar"><a class="wordmark" href="index.html">MACGYVER BOT<span class="muted"> / prototype</span></a><nav aria-label="Main navigation"><a href="index.html">Overview</a><a href="app.html">Workbench →</a></nav></header>\n'
            '<main id="main" class="wrap article"><header><p class="eyebrow">Danger steps</p><h1>In danger right now?</h1><p>If anyone is in danger, call 911 or your local emergency number. Then choose what is happening. This page is a prototype and has not been reviewed by an expert.</p><p class="actions"><a class="button primary" href="tel:911">Call 911</a></p></header>\n'
            f'<nav class="danger-jump" aria-label="Choose what is happening">{"".join(jump)}</nav>\n{"".join(body)}\n</main><footer><div class="wrap"><span>Patrick Iben · MacGyver Bot · {esc(version)}</span><span><a href="index.html">Overview</a> · <a href="app.html">Workbench</a></span></div></footer></body></html>\n')


def scoreboard_html():
    """The scoreboard as a static page, from aggregates only. It carries no dataset text."""
    board = json.loads((ROOT / "knowledge" / "scoreboard.json").read_text(encoding="utf-8"))
    esc = html.escape
    version = json.loads((ROOT / "package.json").read_text())["version"]
    rows = "".join(f"<tr><td>{esc(r['name'])}</td><td>{esc(r['standing'])}</td><td>{esc(r['evidence'])}</td></tr>" for r in board["architectures"])
    sections = []
    for table in board["tables"]:
        keys = list(dict.fromkeys(k for row in table["rows"] for k in row))
        head = "".join(f'<th scope="col">{esc(k)}</th>' for k in keys)
        body = "".join("<tr>" + "".join(f"<td>{esc(str(row.get(k, '')))}</td>" for k in keys) + "</tr>" for row in table["rows"])
        sections.append(f'<section><h2>{esc(table["title"])}</h2><p class="muted small">{esc(table.get("note", ""))}</p><div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>')
    summary = esc(board["summary"]).replace("**What the numbers say.**", "<strong>What the numbers say.</strong>")
    return ('<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">'
            '<meta name="description" content="MacGyver Bot scoreboard: each architecture measured on held-out data, with confidence intervals."><title>Scoreboard · MacGyver Bot</title><link rel="icon" href="data:,"><link rel="stylesheet" href="style.css"></head>\n'
            '<body><a class="skip" href="#main">Skip to content</a>\n<header class="wrap topbar"><a class="wordmark" href="index.html">MACGYVER BOT<span class="muted"> / prototype</span></a><nav aria-label="Main navigation"><a class="danger-link" href="danger.html">In danger?</a><a href="evaluation.html">Evidence</a><a href="app.html">Solver →</a></nav></header>\n'
            f'<main id="main" class="wrap article"><header><p class="eyebrow">Scoreboard</p><h1>What each architecture earned.</h1><p>{summary}</p><p class="muted">{esc(board["scope"])}</p></header>'
            f'<section><h2>Architectures</h2><div class="table-wrap"><table><thead><tr><th scope="col">Architecture</th><th scope="col">Standing</th><th scope="col">Evidence</th></tr></thead><tbody>{rows}</tbody></table></div></section>{"".join(sections)}'
            f'</main><footer><div class="wrap"><span>Patrick Iben · MacGyver Bot · {version}</span><span>Prototype · not reviewed by an expert</span></div></footer></body></html>\n')


def source_files():
    paths = [ROOT / name for name in ("README.md", "LICENSE", "requirements.txt", "package.json", "package-lock.json", "run_tests.py", ".gitignore")] + app_sources() + web_sources()
    for directory, pattern in [("scripts", "*.py"), ("scripts", "runtime-lock.json"), ("tests", "*.py"), ("proving_ground", "*.py"), ("proving_ground", "*.json"), ("proving_ground", "*.jsonl"), ("docs", "*.md"), ("docs", "*-verification.json"), ("docs", "*.jpg"), (".github/workflows", "*.yml")]:
        paths += list((ROOT / directory).glob(pattern))
    # The grading study's rater check items stay out of any bundle a rater could reach.
    held_back = {ROOT / "scripts" / n for n in ("build_grading_study.py", "analyze_grading.py", "grading_precision.py")} | {ROOT / "tests" / "test_grading_study.py", ROOT / "config" / "grading_thresholds.json", ROOT / "docs" / "GRADING_STUDY_PROTOCOL.md"}
    return sorted(set(paths) - held_back)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    lock = json.loads((ROOT / "scripts/runtime-lock.json").read_text())
    for name, expected in lock["files"].items():
        path = DIST / name
        if not path.is_file() or sha(path) != expected:
            raise SystemExit(f"Runtime missing or changed: {name}. Run npm ci and npm run runtime:refresh and review the runtime lock (see the README).")
    # Finder metadata is not application content and must not be published.
    for metadata in DIST.rglob(".DS_Store"):
        metadata.unlink()
    app_dir = DIST / "app_files"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    files = {}
    for path in app_sources():
        rel = path.relative_to(ROOT).as_posix()
        dest = app_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        files[rel] = {"url": f"./app_files/{rel}?v={sha(path)[:16]}"}
    for path in web_sources():
        if path.is_file():
            text = path.read_text()
            if path.name == "app.html":
                text = text.replace("__APP_FILES__", json.dumps(files, indent=2))
            (DIST / path.name).write_text(text)
    (DIST / "danger.html").write_text(danger_html(), encoding="utf-8")
    (DIST / "scoreboard.html").write_text(scoreboard_html(), encoding="utf-8")
    (DIST / ".nojekyll").touch()
    with zipfile.ZipFile(DIST / "macgyver-source.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in source_files():
            info = zipfile.ZipInfo(f"macgyver-bot/{path.relative_to(ROOT).as_posix()}", date_time=(2026, 10, 31, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    approved_public = set(lock["files"]) | {p.name for p in web_sources()} | {".nojekyll", "macgyver-source.zip", "danger.html", "scoreboard.html"}
    manifest = {"app_version": "1.14.0-dev1", "runtime": lock["runtime"], "app_files": {name: sha(app_dir / name) for name in files}, "public_files": {name: sha(DIST / name) for name in sorted(approved_public)}}
    (DIST / "build-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Built {len(files)} app files, landing/evaluation pages, source archive and build manifest in {DIST}")


if __name__ == "__main__":
    build()
