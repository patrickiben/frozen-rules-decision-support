"""Check recorded source quotes against the live pages and list every step beside its quote.

A found quote proves only that the words are on the page; each step still has to be
read against its quote. Pages change, so this is a maintenance check that needs a
network connection, not a build step. `--doc-only` rebuilds the step list offline.
Sites that refuse the script (`live_check: browser`) are compared in a browser instead;
their dated results are read from docs/browser-source-verification.json, not rechecked here.
"""
import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "docs" / "source-verification.json"
DOC = ROOT / "docs" / "WORKFLOW_SOURCES.md"
BROWSER_RECEIPT = ROOT / "docs" / "browser-source-verification.json"
REPLACEMENTS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\xa0": " "})


def comparable(text):
    """Line wrapping, markup splits, ligatures and curly quotes do not change the words."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text).translate(REPLACEMENTS)).lower()


def page_text(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (macgyver-bot source check)"})
    with urlopen(request, timeout=40) as response:
        body = response.read()
    if url.lower().endswith(".pdf"):
        with tempfile.NamedTemporaryFile(suffix=".pdf") as pdf:
            pdf.write(body)
            pdf.flush()
            return subprocess.run(["pdftotext", pdf.name, "-"], capture_output=True, text=True, check=True).stdout
    raw = body.decode("utf-8", "ignore")
    return html.unescape(re.sub(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>", " ", raw))


def quote_sha(quote):
    return hashlib.sha256(comparable(quote).encode()).hexdigest()


def load(name):
    return json.loads((ROOT / "knowledge" / name).read_text(encoding="utf-8"))


def check():
    sources = load("evidence_sources.json")
    report = {"checked_on": date.today().isoformat(), "sources": {}, "quotes": {}}
    for source_id, source in sources.items():
        facts = {key: fact for key, fact in source.get("facts", {}).items() if fact.get("quote")}
        if not facts:
            continue
        if source.get("live_check") == "browser":
            checked = json.loads(BROWSER_RECEIPT.read_text(encoding="utf-8"))["sources"].get(source_id, {})
            missing = [key for key, fact in facts.items() if checked.get("quotes", {}).get(key) != quote_sha(fact["quote"])]
            report["sources"][source_id] = {"url": source["url"], "error": None, "quotes_checked": len(facts), "quotes_found": len(facts) - len(missing),
                                            "missing": missing, "method": "browser", "browser_checked_on": checked.get("checked_on")}
            for key, fact in facts.items():
                if key not in missing:
                    report["quotes"][key] = quote_sha(fact["quote"])
            continue
        try:
            text = comparable(page_text(source["url"]))
            error = None
        except Exception as exc:  # A blocked or moved page is a result to report, not a crash.
            text, error = "", f"{type(exc).__name__}: {exc}"
        missing = [key for key, fact in facts.items() if comparable(fact["quote"]) not in text]
        report["sources"][source_id] = {"url": source["url"], "error": error, "quotes_checked": len(facts),
                                        "quotes_found": len(facts) - len(missing), "missing": missing}
        for key, fact in facts.items():
            if key not in missing:
                report["quotes"][key] = quote_sha(fact["quote"])
    RECEIPT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    checked = sum(row["quotes_checked"] for row in report["sources"].values())
    found = sum(row["quotes_found"] for row in report["sources"].values())
    for source_id, row in report["sources"].items():
        if row["missing"] or row["error"]:
            print(f"PROBLEM {source_id}: {row['error'] or ''} missing {row['missing']}")
    print(f"{found}/{checked} quotes found across {len(report['sources'])} sources")
    return found == checked


def render_doc():
    definitions = load("task_definitions.json")
    sources = load("evidence_sources.json")
    claims = {row["claim_id"]: row for row in load("evidence_claims.json")}
    def cited(claim_id):
        claim = claims[claim_id]
        source = sources[claim["source_id"]]
        quote = source["facts"][claim["source_fact_id"]].get("quote", "(no quote recorded)")
        how = " (checked in a browser, not by the script)" if source.get("live_check") == "browser" else ""
        return f"[{source['publisher']}]({source['url']}): \"{quote}\"{how}"
    def cell(text):
        return str(text).replace("|", "\\|").replace("\n", " ")
    lines = ["# Every step beside its source", "", "Generated by `scripts/check_source_quotes.py` from `knowledge/`. Each row shows what the app tells you and the source's own words. Step times, priorities and the wording that links steps are written for this app. Reporting a quote here does not prove the source is right for your situation.", ""]
    for task_id, definition in definitions.items():
        lines += [f"## {definition['name']}", "", f"`{task_id}` · {definition['area']} · {definition['scope']}", "", "| Step or stop | What the app says | Source's words |", "|---|---|---|"]
        for block in definition.get("blocks", []):
            lines.append(f"| Stop | {cell(block['message'])} | {cell('<br>'.join(cited(c) for c in block.get('claims', [])) or 'Written for this app')} |")
        for caution in definition.get("cautions", []):
            lines.append(f"| Caution | {cell(caution['text'])} | {cell('<br>'.join(cited(c) for c in caution.get('claims', [])))} |")
        for op in definition["operators"]:
            lines.append(f"| {cell(op['name'])} | {cell(op['instruction'])} | {cell('<br>'.join(cited(c) for c in op.get('claims', [])) or 'Written for this app')} |")
        lines.append("")
    cards_path = ROOT / "knowledge" / "stop_cards.json"
    if cards_path.exists():
        lines += ["## Stop cards", "", "| Card | What the app says | Source's words |", "|---|---|---|"]
        for card in json.loads(cards_path.read_text(encoding="utf-8")).values():
            for step in card["steps"]:
                lines.append(f"| {cell(card['title'])} | {cell(step['text'])} | {cell('<br>'.join(cited(c) for c in step.get('claims', [])) or 'Written for this app')} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    passed = True
    if "--doc-only" not in sys.argv:
        passed = check()
    DOC.write_text(render_doc(), encoding="utf-8")
    sys.exit(0 if passed else 1)
