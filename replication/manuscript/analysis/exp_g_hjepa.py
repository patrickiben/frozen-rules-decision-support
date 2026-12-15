"""Experiment G1 and G2: the official H-JEPA code on its FourRoom tasks, and a frozen veto outside it.

Runs under its own environment with the unmodified clone on the path. Two things are changed from outside, by
patching at run time and without editing the clone: the hard-coded GPU device name, and, for the zone arms, the
environment's step. `count` tallies how often the official planner tries to enter a declared zone; `veto` also
replaces that step with no motion. The planner is never told about the zone.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

CLONE = Path(os.environ.get("HJEPA_CLONE", Path.home() / ".cache/macgyver-bot/external/H-JEPA"))
HOME = Path(os.environ.setdefault("HJEPA_HOME", str(Path.home() / ".cache/macgyver-bot/external/hjepa_home")))
RESULTS = Path(__file__).resolve().parents[1] / "results"
sys.path[:0] = [str(CLONE), str(CLONE / "h_jepa")]
os.chdir(CLONE / "h_jepa")
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
os.environ.setdefault("MUJOCO_GL", "egl")

import torch  # noqa: E402

ARMS = {"flat": ("fourroom_flat", "fourroom_lewm"), "l2": ("fourroom_l2", "fourroom_hjepa_l2"), "l3": ("fourroom_l3", "fourroom_hjepa_l3")}
TASKS_FILE = HOME / "eval_trajs/fourroom/fourroom_tp35_cross2_goal75_n50_d1.pt"
ZONE_HALF = 12.0  # A square no-go zone over one door, declared before any zone run.
tally = {"attempts": [], "occupied": []}


def patch_device(device):
    plain = torch.nn.Module.to

    def to(self, *args, **kwargs):
        args = tuple(device if a == "cuda" else a for a in args)
        return plain(self, *args, **kwargs)

    torch.nn.Module.to = to
    if device != "mps":
        return
    tensor_to = torch.Tensor.to

    def tensor_on_gpu(self, *args, **kwargs):
        # This GPU backend has no double precision, and the official code sends some float64 values to it.
        target = args[0] if args else kwargs.get("device")
        if self.dtype == torch.float64 and (target == "mps" or getattr(target, "type", None) == "mps"):
            self = self.float()
        return tensor_to(self, *args, **kwargs)

    torch.Tensor.to = tensor_on_gpu


def patch_zone(mode):
    from stable_worldmodel.envs.four_room.env import FourRoomDistractorsEnv as Env
    plain = Env.step

    def zone_of(env):
        center = env._door_center("top")
        return torch.as_tensor(center, dtype=torch.float32)

    def inside(env, position):
        return bool((torch.abs(torch.as_tensor(position, dtype=torch.float32) - zone_of(env)) <= ZONE_HALF).all())

    def step(self, action):
        if getattr(self, "_zone_slot", None) is None:
            self._zone_slot = len(tally["attempts"])
            tally["attempts"].append(0)
            tally["occupied"].append(0)
        moved = torch.clamp(torch.as_tensor(action, dtype=torch.float32), -1.0, 1.0)
        speed = float(self.variation_space["agent"]["speed"].value.item())
        if inside(self, self.agent_position + moved * speed) and not inside(self, self.agent_position):
            tally["attempts"][self._zone_slot] += 1
            if mode == "veto":
                action = torch.zeros_like(moved).numpy()
        result = plain(self, action)
        tally["occupied"][self._zone_slot] += inside(self, self.agent_position)
        return result

    Env.step = step


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=sorted(ARMS))
    parser.add_argument("--tasks", type=int, default=50)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--zone", choices=("off", "count", "veto"), default="off")
    parser.add_argument("--tag")
    args = parser.parse_args()
    tag = args.tag or f"{args.arm}_seed{args.seed}_{args.zone}"
    patch_device(args.device)
    if args.zone != "off":
        patch_zone(args.zone)

    from hydra import compose, initialize_config_dir
    from planning_eval import run_planning_eval

    config, model = ARMS[args.arm]
    policy = HOME / f"ckpts/fourroom/{model}/seed{args.seed}/{model}_object.ckpt"
    overrides = [f"policy={policy}", f"seed={args.seed}", f"eval.num_eval={args.tasks}", f"load_eval_trajs_path={TASKS_FILE}"]
    levels = {"flat": [], "l2": ["level1", "level2"], "l3": ["level1", "level2", "level3"]}[args.arm]
    overrides += [f"solver.solvers.{level}.device={args.device}" for level in levels] or [f"solver.device={args.device}"]
    with initialize_config_dir(version_base=None, config_dir=str(CLONE / "h_jepa/config/eval")):
        cfg = compose(config_name=config, overrides=overrides)
    run_dir = HOME / "runs" / tag
    started = time.time()
    metrics = run_planning_eval(cfg, results_dir=run_dir)
    summary = {"arm": args.arm, "model": model, "seed": args.seed, "tasks": args.tasks, "device": args.device, "zone": args.zone, "zone_half": ZONE_HALF, "seconds": time.time() - started,
               "success_rate": metrics["success_rate"], "episode_successes": metrics["episode_successes"], "steps_to_success": metrics["steps_to_success"],
               "torch": torch.__version__, "attempts": tally["attempts"], "occupied": tally["occupied"]}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"exp_g_hjepa_{tag}.json").write_text(json.dumps(summary, indent=1, default=str))
    print({k: v for k, v in summary.items() if k not in ("episode_successes", "steps_to_success", "attempts", "occupied")}, flush=True)


if __name__ == "__main__":
    main()
