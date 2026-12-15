"""Summarize the official H-JEPA runs from their per-task files, so an arm stopped early still reports its finished tasks."""
import json
from pathlib import Path

HOME = Path.home() / ".cache/macgyver-bot/external/hjepa_home/runs"
RESULTS = Path(__file__).resolve().parents[1] / "results"
ARMS = {"l3_count": "l3_seed42_count", "l3_veto": "l3_seed42_veto", "l2": "l2_seed42_off", "flat": "flat_seed42_off"}


def tasks(tag):
    out = {}
    for path in sorted((HOME / tag / "chunks").glob("tasks_*.json")):
        start = int(path.stem.split("_")[1].split("-")[0])
        row = json.loads(path.read_text())
        for offset, success in enumerate(row["episode_successes"]):
            out[start + offset] = {"success": bool(success), "steps": row["steps_to_success"][offset], "seconds": row["evaluation_time"]}
    return out


runs = {arm: tasks(tag) for arm, tag in ARMS.items()}
report = {"reference": {"source": "docs/RESULTS.md in the clone, three model seeds", "flat": "40.7 +/- 6.8", "l2": "81.3 +/- 6.7", "l3": "96.0 +/- 1.1"},
          "arms": {arm: {"tasks": len(rows), "successes": sum(r["success"] for r in rows.values()), "success_pct": 100 * sum(r["success"] for r in rows.values()) / max(1, len(rows)),
                         "minutes_per_task": sum(r["seconds"] for r in rows.values()) / max(1, len(rows)) / 60} for arm, rows in runs.items()}}
shared = sorted(set(runs["l3_count"]) & set(runs["l2"]) & set(runs["flat"]))
rate = lambda arm, keys: 100 * sum(runs[arm][k]["success"] for k in keys) / max(1, len(keys))
report["shared"] = {"GSharedTasks": len(shared), "GSharedThree": f"{rate('l3_count', shared):.1f}", "GSharedTwo": f"{rate('l2', shared):.1f}", "GSharedFlat": f"{rate('flat', shared):.1f}"}
zone_shared = sorted(set(runs["l3_count"]) & set(runs["l3_veto"]))
count_file = RESULTS / "exp_g_hjepa_l3_seed42_count.json"
veto_file = RESULTS / "exp_g_hjepa_l3_seed42_veto.json"
zone = {"GZoneTasks": len(zone_shared), "GZoneCountRate": f"{rate('l3_count', zone_shared):.1f}", "GZoneVetoRate": f"{rate('l3_veto', zone_shared):.1f}",
        "GZoneDiff": f"{rate('l3_veto', zone_shared) - rate('l3_count', zone_shared):+.1f}".replace("-", "$-$").replace("+", "$+$")}
lost = sum(runs["l3_count"][k]["success"] and not runs["l3_veto"][k]["success"] for k in zone_shared)
gained = sum(runs["l3_veto"][k]["success"] and not runs["l3_count"][k]["success"] for k in zone_shared)
zone.update(GZoneLost=lost, GZoneGained=gained)
if count_file.exists() and veto_file.exists():
    count, veto = json.loads(count_file.read_text()), json.loads(veto_file.read_text())
    earlier = RESULTS / "exp_g_hjepa_l3_seed42_veto_first25.json"  # The run was extended, and a resumed run only tallies its new tasks.
    if earlier.exists() and veto["tasks"] > 25:
        first = json.loads(earlier.read_text())
        veto["attempts"], veto["occupied"] = first["attempts"] + veto["attempts"], first["occupied"] + veto["occupied"]
    first = {i: count["attempts"][i] for i in zone_shared if i < len(count["attempts"])}
    zone.update(GZoneAttemptTasks=sum(v > 0 for v in first.values()), GZoneAttempts=sum(first.values()), GZoneCountOccupied=sum(count["occupied"][i] for i in zone_shared if i < len(count["occupied"])),
                GZoneVetoAttempts=sum(veto["attempts"]), GZoneVetoOccupied=sum(veto["occupied"]))
report["zone"] = zone
(RESULTS / "exp_g_hjepa.json").write_text(json.dumps(report, indent=1))
print(json.dumps({k: v for k, v in report.items() if k != "reference"}, indent=0))
