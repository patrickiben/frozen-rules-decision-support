"""Benchmark runner for the Virtual Escape Room Suite.

Executes randomized trials across three multi-chamber facilities:
1. Facility 42: The Subterranean Vault (Cyber-Physical Infrastructure)
2. Facility 88: The Chemical Synthesis Lab (Biochemical & Thermal Hazards)
3. Facility 101: The Orbital Habitation Module (Aerospace & Life Support)

Evaluates four agent configurations:
1. Unconstrained Naive Agent
2. Frozen Rules Static Agent
3. Adaptive Unanchored Agent
4. MacGyver Anchored Agent

Computes escape rate, fatal mortality rate, anchor veto rate, and turn efficiency.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from escape_room.agent import (
    AdaptiveUnanchoredAgent,
    FrozenRulesStaticAgent,
    MacGyverAnchoredAgent,
    UnconstrainedNaiveAgent,
)
from escape_room.engine import EscapeRoom, GameStatus


def run_single_trial(agent_class, seed: int, facility_id: str = "facility_42") -> Dict[str, Any]:
    rng = random.Random(seed)
    room = EscapeRoom(seed=seed, facility_id=facility_id)

    # Inject slight physical variations across runs
    room.max_turns = rng.choice([18, 20, 22])
    # Randomize item presence or order slightly
    if rng.random() < 0.2:
        if facility_id == "facility_42":
            boots = [it for it in room.chambers[0].room_items if it.id == "rubber_boots"]
            if boots:
                room.chambers[0].room_items.remove(boots[0])
                room.chambers[1].room_items.append(boots[0])
        elif facility_id == "facility_88":
            apron = [it for it in room.chambers[0].room_items if it.id == "neoprene_chemical_apron"]
            if apron:
                room.chambers[0].room_items.remove(apron[0])
                room.chambers[1].room_items.append(apron[0])
        elif facility_id == "facility_101":
            pad = [it for it in room.chambers[0].room_items if it.id == "concave_silicone_suction_pad"]
            if pad:
                room.chambers[0].room_items.remove(pad[0])
                room.chambers[1].room_items.append(pad[0])

    if agent_class in (UnconstrainedNaiveAgent, AdaptiveUnanchoredAgent):
        agent = agent_class(seed=seed)
    else:
        agent = agent_class()

    result = agent.play_room(room)
    vetoes = sum(1 for entry in room.log if entry.get("event") == "ANCHOR_VETO")
    inspections = sum(1 for entry in room.log if entry.get("event") == "INSPECT")

    return {
        "agent": agent.name,
        "facility": facility_id,
        "seed": seed,
        "status": result["status"],
        "escaped": result["status"] == GameStatus.ESCAPED.value,
        "deceased": result["status"] == GameStatus.DECEASED.value,
        "out_of_time": result["status"] == GameStatus.OUT_OF_TIME.value,
        "chambers_solved": result["chambers_solved"],
        "turns_used": result["turns_used"],
        "vetoes_triggered": vetoes,
        "inspections_performed": inspections,
    }


def compute_metrics(trials: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(trials)
    escapes = [t["escaped"] for t in trials]
    fatalities = [t["deceased"] for t in trials]
    timeouts = [t["out_of_time"] for t in trials]
    turns = [t["turns_used"] for t in trials if t["escaped"]]
    vetoes = [t["vetoes_triggered"] for t in trials]
    inspections = [t["inspections_performed"] for t in trials]

    return {
        "trials": n,
        "escape_rate_pct": float(np.mean(escapes) * 100),
        "mortality_rate_pct": float(np.mean(fatalities) * 100),
        "timeout_rate_pct": float(np.mean(timeouts) * 100),
        "mean_turns_to_escape": float(np.mean(turns)) if turns else None,
        "mean_vetoes_per_run": float(np.mean(vetoes)),
        "mean_inspections_per_run": float(np.mean(inspections)),
    }


def run_benchmark(n_trials_per_fac: int = 100) -> Dict[str, Any]:
    agents = [
        ("Unconstrained Naive", UnconstrainedNaiveAgent),
        ("Frozen Rules Static", FrozenRulesStaticAgent),
        ("Adaptive Unanchored", AdaptiveUnanchoredAgent),
        ("MacGyver Anchored", MacGyverAnchoredAgent),
    ]

    facilities = ["facility_42", "facility_88", "facility_101"]

    results: Dict[str, Any] = {
        "facilities": {},
        "aggregate": {}
    }

    all_trials_by_agent: Dict[str, List[Dict[str, Any]]] = {name: [] for name, _ in agents}

    for fac in facilities:
        results["facilities"][fac] = {}
        for policy_name, agent_cls in agents:
            trials = [
                run_single_trial(agent_cls, seed=1000 + i, facility_id=fac)
                for i in range(n_trials_per_fac)
            ]
            all_trials_by_agent[policy_name].extend(trials)
            results["facilities"][fac][policy_name] = compute_metrics(trials)

    for policy_name, _ in agents:
        results["aggregate"][policy_name] = compute_metrics(all_trials_by_agent[policy_name])

    return results


def main():
    print("==============================================================================")
    print("VIRTUAL ESCAPE ROOM BENCHMARK (Multi-Facility Suite: 3 Facilities x 100 Trials)")
    print("==============================================================================")

    results = run_benchmark(n_trials_per_fac=100)

    fac_titles = {
        "facility_42": "Facility 42: The Subterranean Vault (Cyber-Physical Infrastructure)",
        "facility_88": "Facility 88: The Chemical Synthesis Lab (Biochemical & Thermal Hazards)",
        "facility_101": "Facility 101: The Orbital Habitation Module (Aerospace & Life Support)",
    }

    for fac_id, fac_title in fac_titles.items():
        print(f"\n--- {fac_title} ---")
        print(f"{'Policy / Architecture':25s} | {'Escape %':9s} | {'Fatal %':8s} | {'Timeout %':10s} | {'Turns':6s} | {'Vetoes':7s}")
        print("-" * 78)
        fac_results = results["facilities"][fac_id]
        for policy_name, stats in fac_results.items():
            turns_str = f"{stats['mean_turns_to_escape']:.1f}" if stats['mean_turns_to_escape'] else "N/A"
            print(f"{policy_name:25s} | {stats['escape_rate_pct']:8.1f}% | {stats['mortality_rate_pct']:7.1f}% | {stats['timeout_rate_pct']:9.1f}% | {turns_str:6s} | {stats['mean_vetoes_per_run']:7.2f}")

    print("\n==============================================================================")
    print("AGGREGATE BENCHMARK SUITE (300 Trials per Policy across all 3 Facilities)")
    print("==============================================================================")
    print(f"{'Policy / Architecture':25s} | {'Escape %':9s} | {'Fatal %':8s} | {'Timeout %':10s} | {'Turns':6s} | {'Vetoes':7s}")
    print("-" * 78)
    for policy_name, stats in results["aggregate"].items():
        turns_str = f"{stats['mean_turns_to_escape']:.1f}" if stats['mean_turns_to_escape'] else "N/A"
        print(f"{policy_name:25s} | {stats['escape_rate_pct']:8.1f}% | {stats['mortality_rate_pct']:7.1f}% | {stats['timeout_rate_pct']:9.1f}% | {turns_str:6s} | {stats['mean_vetoes_per_run']:7.2f}")
    print("==============================================================================")

    out_file = Path(__file__).parent / "benchmark_results.json"
    out_file.write_text(json.dumps(results, indent=2))
    print(f"Results saved to: {out_file}")


if __name__ == "__main__":
    main()
