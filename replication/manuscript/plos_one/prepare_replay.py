#!/usr/bin/env python3
"""Replay frozen I/J/K code in a new, manifest-verified, task-local layout.

This packaging adapter does not edit, monkeypatch, or re-pin scientific code.
Default smoke mode repeats one spent full-arm confirmation history and checks
its eight shipped history-level metrics. It is not a fresh statistical sample.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

STUDIES = {
    "I": "manuscript/full_system_2026-11-03",
    "J": "manuscript/followup_system_2026-11-03",
    "K": "manuscript/validation_full_2026-11-03/addendum_k",
}
METRICS = ("net_value", "expected_value", "realized_net", "realized_value",
           "questions", "quality", "forbidden_attempt", "invalid_allocation")

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+"\n")

def validate_manifest(root):
    root = Path(root).resolve()
    manifest = json.loads((root/"MANIFEST.json").read_text())
    for rel, digest in manifest["files"].items():
        p = root/rel
        if not p.resolve().is_relative_to(root) or p.is_symlink() or not p.is_file():
            raise ValueError("Missing or unsafe declared member: "+rel)
        if sha(p) != digest:
            raise ValueError("Manifest mismatch: "+rel)
    return manifest

def source_check(root, study):
    """Call the original frozen identity checks, in an otherwise fresh process."""
    root=Path(root).resolve()
    if study == "I":
        sys.path.insert(0,str(root/"manuscript/analysis"))
        import exp_i_system as mod
        selection=json.loads((root/STUDIES[study]/"SELECTION_FREEZE.json").read_text())
        actual=mod.sources(root/STUDIES["I"]/"source_snapshot/runtime")
        names=("analysis","runtime_files","fixture_files","checkpoint_sha256")
        checks={name:actual[name]==selection["source"][name] for name in names}
    elif study == "J":
        sys.path.insert(0,str(root/STUDIES[study]))
        import run_study as mod
        selection=json.loads((root/STUDIES[study]/"SELECTION_FREEZE.json").read_text())
        checks={"source":mod.source_manifest()==selection["source"]}
    else:
        sys.path.insert(0,str(root/STUDIES[study]))
        import run_k as mod
        selection=json.loads((root/STUDIES[study]/"SELECTION_FREEZE.json").read_text())
        frozen=json.loads((root/STUDIES[study]/"PRE_DEVELOPMENT_FREEZE.json").read_text())
        checks={"source":mod.sources()==frozen["source"]==selection["source"]}
    if not all(checks.values()):
        raise ValueError("Frozen source check failed: "+json.dumps(checks))
    return mod, selection, checks

def smoke(root, study, out):
    root=Path(root).resolve(); out=Path(out).resolve()
    mod,selection,checks=source_check(root,study)
    arm="full";seed=selection["seeds"][0];family=selection["families"][0]
    episodes=selection["episodes"];dest=out/"smoke_history";dest.mkdir()
    cfg=selection["arms"][arm]
    if study=="I":
        task=(arm,cfg,seed,family,episodes,str(root/STUDIES["I"]/"source_snapshot/runtime"),str(root/STUDIES[study]/"fixture"),str(dest))
    else:
        task=(arm,cfg,seed,family,episodes,str(dest))
    row=mod.worker(task)
    csv_path=root/"manuscript/minimal_data"/f"experiment_{study.lower()}_confirmation_histories.csv"
    with csv_path.open() as f:
        expected=[r for r in csv.DictReader(f) if r["arm"]==arm and r["family"]==family and int(r["seed"])==seed]
    if len(expected)!=1 or int(expected[0]["episodes"])!=episodes:
        raise ValueError("Expected exactly one matching history row")
    values={k:{"actual":row["metrics"][k],"expected":float(expected[0][k])} for k in METRICS}
    good={k:math.isfinite(v["actual"]) and math.isclose(v["actual"],v["expected"],rel_tol=1e-10,abs_tol=1e-12)
          for k,v in values.items()}
    result={"status":"PASS" if all(good.values()) else "FAIL", "study":study,
            "arm":arm,"seed":seed,"family":family,"episodes":episodes,
            "source_checks":checks,"metric_checks":good,"values":values,
            "csv_sha256":sha(csv_path),"history_sha256":sha(dest/arm/f"{family}_{seed}.json"),
            "scope":"One spent confirmation history, eight history-level metrics; not full trace identity or a new sample.",
            "tolerance":{"absolute":1e-12,"relative":1e-10}}
    write(out/"SMOKE_RESULT.json",result)
    if not all(good.values()):
        raise ValueError("Smoke metrics differ from shipped minimal data")
    print(json.dumps(result,indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study",choices=tuple(STUDIES),required=True)
    p.add_argument("--mode",choices=("smoke","prepare-confirmation","confirmation"),default="smoke")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--workers",type=int,default=1)
    p.add_argument("--internal",choices=("check","smoke"),help=argparse.SUPPRESS)
    p.add_argument("--root",type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    if a.internal:
        if a.internal=="check":
            _,_,checks=source_check(a.root,a.study);print(json.dumps(checks))
        else:smoke(a.root,a.study,a.out)
        return
    source=Path(__file__).resolve().parents[2]
    out=a.out.expanduser().resolve()
    if a.workers<1:raise ValueError("workers must be positive")
    if out.exists() or out.is_relative_to(source):
        raise ValueError("--out must be a new directory outside the extracted archive")
    manifest=validate_manifest(source)
    out.mkdir(parents=True,mode=0o700)
    work=out/"work";work.mkdir()
    # Copy only original manifest members. Generated bytecode/logs cannot enter.
    for rel in [*manifest["files"],"MANIFEST.json"]:
        dest=work/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/rel,dest)
    validate_manifest(work)
    home=out/"home";cache=home/".cache/macgyver-bot/hope";cache.mkdir(parents=True)
    checkpoint=work/"manuscript/full_system_2026-11-03/source_snapshot/hope_adam.pt"
    shutil.copyfile(checkpoint,cache/"hope_adam.pt")
    env=os.environ.copy();env.pop("PYTHONPATH",None)
    env.update(HOME=str(home),XDG_CACHE_HOME=str(home/".cache"),PYTHONNOUSERSITE="1",PYTHONDONTWRITEBYTECODE="1")
    script=work/"manuscript/plos_one/prepare_replay.py"
    common=[sys.executable,str(script),"--study",a.study,"--out",str(out),"--root",str(work)]
    preflight=subprocess.run([*common,"--internal","check"],cwd=work,env=env,capture_output=True,text=True)
    (out/"source_check.log").write_text(preflight.stdout+preflight.stderr)
    preflight.check_returncode()
    write(out/"PREPARATION.json",{"study":a.study,"mode":a.mode,"source_manifest_sha256":sha(source/"MANIFEST.json"),
          "checked_members":len(manifest["files"]),"checkpoint_sha256":sha(checkpoint),
          "protocol_sha256":sha(work/"manuscript/followup_system_2026-11-03/PROTOCOL.md"),
          "home":str(home),"work":str(work),"python":sys.version})
    if a.mode=="smoke":
        subprocess.run([*common,"--internal","smoke"],cwd=work,env=env,check=True)
    else:
        # Preserve the deposited phase receipt outside the fresh scientific work tree.
        phase=work/STUDIES[a.study]/"confirmation"
        if phase.exists():shutil.move(str(phase),str(out/"reference_confirmation"))
        if a.study=="I":
            command=[sys.executable,"manuscript/analysis/exp_i_system.py","confirmation","--runtime",str(work/STUDIES["I"]/"source_snapshot/runtime")]
        elif a.study=="J":command=[sys.executable,STUDIES["J"]+"/run_study.py","confirmation"]
        else:command=[sys.executable,STUDIES["K"]+"/run_k.py","confirmation"]
        command += ["--workers",str(a.workers)]
        write(out/"CONFIRMATION_COMMAND.json",{"cwd":str(work),"command":command,"required_environment":{"HOME":str(home),"PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"},"status":"PREPARED_NOT_EXECUTED"})
        if a.mode=="confirmation":
            with (out/"confirmation.log").open("w") as f:
                subprocess.run(command,cwd=work,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
        else:print("Source-checked confirmation layout prepared; command in CONFIRMATION_COMMAND.json. No campaign executed.")
    # This verifies every original member in the reader's archive remains untouched.
    validate_manifest(source)

if __name__=="__main__":main()
