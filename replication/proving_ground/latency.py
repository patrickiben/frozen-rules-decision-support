"""Latency only. No claim about any quick tier beyond these timings on this machine."""
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import independent_problems as I  # noqa: E402
from macgyver.pipeline import MacGyverPipeline  # noqa: E402


def timings(fn, texts):
    out = []
    for text in texts:
        start = time.perf_counter()
        fn(text)
        out.append((time.perf_counter() - start) * 1000)
    out.sort()
    return {"n": len(out), "median_ms": statistics.median(out), "p95_ms": out[int(len(out) * .95)]}


texts = [t for rows in I.WORKFLOWS.values() for t in rows][:120]
pipeline = MacGyverPipeline()
report = {"machine": platform.processor() or platform.machine(), "note": "Latency only. Not a claim about safety or usefulness.",
          "reflex": timings(lambda t: pipeline.run_reflex_only({"problem_text": t}), texts)}
try:
    import needle
    agent = needle.Needle()
    report["needle3_embed"] = timings(agent.embed, texts)
except ImportError:
    report["needle3_embed"] = "not installed"
Path(__file__).with_name("latency_results.json").write_text(json.dumps(report, indent=1))
print(report)
