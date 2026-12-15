#!/usr/bin/env python3
"""G14 automatable checks for the PLOS ONE study guide and companion (written 2026-11-11).

Checks, against the submitted manuscript PDF and the S1 to S7 Appendix PDFs in submission_bundle/:
  1. every numeric token in the teaching text appears in the sources (signed values must match their sign),
     apart from a reasoned allowlist of labeled illustrative or derived values;
  2. every "lines N-M" range starts at a section heading and ends just before the next one;
  3. lessons P01-P10 each carry the six G14 labels, in order and non-empty;
  4. the self-test has T01-T12 with an answer each, four core, four boundary, and four transfer items;
  5. each quoted global nonclaim appears verbatim in the manuscript;
  6. readability (Flesch-Kincaid grade, sentence lengths), reported against G14's targets.
Usage: python3 check_companion.py [--write]   exit 0 pass, 1 any failure; --write saves VALIDATION.json
"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCES = [ROOT / 'submission_bundle/Manuscript.pdf'] + [ROOT / f'submission_bundle/S{i}_Appendix.pdf' for i in range(1, 8)]
EDITIONS = [HERE / 'STUDY_GUIDE.md', HERE / 'COMPANION.md']
SECTION_STARTS = {1, 59, 60, 75, 113, 169, 215, 239, 274, 286, 301, 302, 345, 362, 404, 425, 437, 454, 465,
                  514, 515, 524, 530, 542, 555, 570, 576, 598, 635, 660, 687}
LAST_LINE = 697
ALLOW = {  # value: reason (each value is labeled in the text as illustrative or as arithmetic on paper values)
    '−0.09': 'W04 illustrative input', '−0.08': 'W04 illustrative input and its mean', '−0.07': 'W04 illustrative input',
    '−0.01': 'W04 centered illustrative value', '0.00': 'W04 centered illustrative value', '+0.01': 'W04 centered illustrative value',
    '0.02': 'W01 arithmetic 0.12 − 0.10; T09 illustrative bound', '0.002': 'W02 arithmetic 1 − α + λ',
    '0.000435': 'W03 arithmetic 0.87% of 0.05', '0.04': 'T09 illustrative 2B',
}
LABELS = ['Where we are', 'What the passage is doing', 'In ordinary language', 'Evidence status',
          'Do not accidentally conclude', 'Try it']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def source_text():
    parts = []
    for p in SOURCES:
        t = subprocess.run(['pdftotext', '-layout', str(p), '-'], capture_output=True, text=True, check=True).stdout
        parts.append('\n'.join(re.sub(r'\s+\d{1,4}\s*$', '', l) for l in t.split('\n')))  # drop printed line numbers
    return ' '.join(' '.join(parts).split())


def strip_structural(t):
    t = re.sub(r'https?://\S+', ' ', t)
    t = re.sub(r'`[0-9a-f]{40,64}`', ' ', t)
    t = re.sub(r'SHA-256|\b\d+-page\b|11 November 2026|\b2B\b', ' ', t)
    t = re.sub(r'\b(Levels?|Tables?|Figs?|Propositions?|Remarks?) \d+( and \d+)?', ' ', t)
    t = re.sub(r'equations \(1\) and \(2\)', ' ', t)
    t = re.sub(r'\b[A-Z]{1,2}\d{1,2}\b', ' ', t)               # B6, D10, A18, M01, S1, P01, T12, G3, L0
    t = re.sub(r'\blines? \d+–\d+', ' ', t)
    t = re.sub(r'^\|.*\|$', ' ', t, flags=re.M) if False else t
    return t


def numbers(t):
    t = strip_structural(t)
    return re.findall(r'(?<![\w.])[+−-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)%?', t)


def main():
    write = '--write' in sys.argv
    src = source_text()
    report = {'sources': {p.name: sha(p) for p in SOURCES}, 'editions': {}, 'failures': []}
    for ed in EDITIONS:
        text = ed.read_text()
        rec = {'markdown_sha256': sha(ed)}
        # 1. numeric tokens
        body = re.sub(r'^\| \*\*R\d{2}\*\* \|.*$', ' ', text, flags=re.M)  # coverage table rows: checked in 2
        toks, missing, allowed = numbers(body), [], []
        for tok in toks:
            v = tok.rstrip(',')
            if v in ALLOW:
                allowed.append(v); continue
            bare = v.rstrip('%')
            if v in src or (v.endswith('%') and bare in src) or v.replace(',', '') in src:
                continue
            missing.append(v)
        rec['numeric_tokens'] = len(toks)
        rec['allowlisted'] = sorted(set(allowed))
        rec['not_found_in_sources'] = sorted(set(missing))
        if missing:
            report['failures'].append(f'{ed.name}: numbers not found in sources: {sorted(set(missing))}')
        # 2. line ranges
        bad = []
        for a, b in re.findall(r'(\d+)–(\d+)', ' '.join(re.findall(r'lines? \d+–\d+', text)) + ' ' +
                               ' '.join(re.findall(r'^\| \*\*R\d{2}\*\* \|[^|]*\| (\d+–\d+) \|', text, flags=re.M))):
            a, b = int(a), int(b)
            if a not in SECTION_STARTS or not (b + 1 in SECTION_STARTS or b == LAST_LINE):
                bad.append(f'{a}–{b}')
        rec['line_ranges_bad'] = bad
        if bad:
            report['failures'].append(f'{ed.name}: line ranges off section boundaries: {bad}')
        # 6. readability
        prose = re.sub(r'^\s*(#.*|\|.*|---+)\s*$', ' ', text, flags=re.M)
        prose = re.sub(r'`[^`]*`|\[([^\]]+)\]\([^)]+\)', lambda m: m.group(1) or ' ', prose)
        prose = prose.split('## Global nonclaims')[0]  # verbatim quotations from the paper are not teaching prose
        prose = re.sub(r'[*_>]', ' ', prose)
        blocks = re.split(r'\n\s*\n|\n(?=\s*(?:-|\d+\.)\s)', prose)
        sents = [s for b in blocks for s in re.split(r'(?<=[.?!:;])\s+(?=[A-Z"(])', ' '.join(re.sub(r'^\s*(?:-|\d+\.)\s+', '', b).split()))
                 if len(s.split()) >= 3]
        words = [w for s in sents for w in s.split()]
        syl = lambda w: max(1, len(re.findall(r'[aeiouy]+', re.sub(r'(?:e|es|ed)$', '', w.lower()))))
        fk = 0.39 * len(words) / len(sents) + 11.8 * sum(syl(w) for w in words) / len(words) - 15.59
        long = [s for s in sents if len(s.split()) > 30]
        rec['readability'] = {'sentences': len(sents), 'mean_words': round(len(words) / len(sents), 1),
                              'max_words': max(len(s.split()) for s in sents), 'over_30_words': len(long),
                              'flesch_kincaid_grade': round(fk, 1), 'targets': 'grade <= 10, every sentence <= 30 words'}
        rec['sentences_over_30_words'] = long
        report['editions'][ed.name] = rec
    comp = (HERE / 'COMPANION.md').read_text()
    # 3. six labels per lesson
    for i in range(1, 11):
        m = re.search(rf'### P{i:02d}\..*?(?=\n### |\n## )', comp, re.S)
        if not m:
            report['failures'].append(f'P{i:02d} missing'); continue
        pos = [m.group(0).find(f'**{l}:**') for l in LABELS]
        if -1 in pos or pos != sorted(pos):
            report['failures'].append(f'P{i:02d}: labels missing or out of order')
        for l in LABELS:
            mm = re.search(rf'\*\*{re.escape(l)}:\*\*[ \t]*(\S)', m.group(0))  # content must be on the label's own line
            if not mm:
                report['failures'].append(f'P{i:02d}: empty "{l}"')
    # 4. self-test structure
    items = re.findall(r'^#### T(\d{2})\. (Core|Boundary|Transfer):', comp, re.M)
    kinds = [k for _, k in items]
    ok = ([n for n, _ in items] == [f'{i:02d}' for i in range(1, 13)] and kinds.count('Core') == 4 and
          kinds.count('Boundary') == 4 and kinds.count('Transfer') == 4 and
          len(re.findall(r'^\*\*Answer:\*\* [A-D]\.', comp, re.M)) == 12)
    report['self_test'] = {'items': len(items), 'core': kinds.count('Core'), 'boundary': kinds.count('Boundary'),
                           'transfer': kinds.count('Transfer'), 'ok': ok}
    if not ok:
        report['failures'].append('self-test structure')
    # 5. nonclaims verbatim
    ms = ' '.join(subprocess.run(['pdftotext', str(SOURCES[0]), '-'], capture_output=True, text=True).stdout.split())
    ms = re.sub(r'(\w)- (\w)', r'\1-\2', ms)
    quotes = re.findall(r'^- "(.+?)"\s*$', comp.split('## Global nonclaims')[1], re.M)
    nf = [q for q in quotes if q.rstrip('.') not in ms]
    report['nonclaims'] = {'quoted': len(quotes), 'not_verbatim': nf}
    if nf or len(quotes) < 5:
        report['failures'].append(f'nonclaims not verbatim: {nf}')
    report['result'] = 'PASS' if not report['failures'] else 'FAIL'
    if write:
        (HERE / 'VALIDATION.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({k: report[k] for k in ('result', 'failures', 'self_test', 'nonclaims')}, ensure_ascii=False, indent=1))
    for n, r in report['editions'].items():
        print(n, '| numeric tokens', r['numeric_tokens'], '| not found', r['not_found_in_sources'], '| bad ranges', r['line_ranges_bad'], '|', r['readability'])
    sys.exit(0 if not report['failures'] else 1)


if __name__ == '__main__':
    main()
