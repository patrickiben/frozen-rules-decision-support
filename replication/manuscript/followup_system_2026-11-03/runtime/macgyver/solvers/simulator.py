"""A small physics simulator for three problem classes, with declared parameters. Standard library only.

Cold: steady heat loss through layers, with a lumped body. Leak: hoop load, material
limits and orifice flow while an engine warms. Strap: load against strength with fatigue.
Every number comes from knowledge/physics.json, which says whether it is sourced or
assumed. Results describe this model under those assumptions, not real outcomes.
"""
import json
import math
import random
import zlib
from pathlib import Path

from macgyver.solvers import text as T

KNOWLEDGE = Path(__file__).resolve().parents[2] / "knowledge"
PSI_TO_PA = 6894.76
G = 9.81
STEPS = 12
WORLDS = 100
HOLD_LIMIT_DROP_C = 2.0  # A core drop of 2 C takes a person to about 35 C.
COOLANT_LOSS_LIMIT = 0.5
_PHYSICS = None


def physics():
    global _PHYSICS
    if _PHYSICS is None:
        _PHYSICS = json.loads((KNOWLEDGE / "physics.json").read_text(encoding="utf-8"))
    return _PHYSICS


def _sample(entry, rng):
    if not isinstance(entry, dict):
        return entry
    if rng is None or not entry.get("uncertainty_share"):
        return entry["value"]
    return entry["value"] * max(0.05, rng.gauss(1.0, entry["uncertainty_share"] / 2))


class World:
    """One draw of every uncertain value, or the nominal values when rng is None."""

    def __init__(self, rng=None, limit_of=None):
        self.rng = rng
        self.c = {k: _sample(v, rng) for k, v in physics()["constants"].items()}
        self.cache = {}
        self.limit_of = limit_of

    def item(self, phrase, path):
        key = T.item_key(phrase)
        entry = physics()["items"].get(key, {})
        for part in path:
            entry = entry.get(part, {}) if isinstance(entry, dict) else {}
        if not entry:
            return None
        memo = (key,) + tuple(path)
        if memo not in self.cache:
            self.cache[memo] = _sample(entry, self.rng)
        return self.cache[memo]

    def limit(self, phrase):
        key = T.item_key(phrase)
        if key is None:
            return None
        record = T.limits()[key]["max_service"]
        memo = (key, "limit")
        if memo not in self.cache:
            value = record["value_c"]
            self.cache[memo] = value if self.rng is None else self.rng.gauss(value, record["uncertainty_c"] / 2)
        return self.cache[memo]


# ---- cold ---------------------------------------------------------------------

def h_conv(world, wind_ms):
    return world.c["h_conv_a"] * max(wind_ms, 0.1) ** world.c["h_conv_exp"]


def body_heat_loss_w(world, ambient_c, wind_ms, added_r=0.0, reflect=0.0, base_clo=None):
    clo = world.c["base_clo"] if base_clo is None else base_clo
    air_r = 1.0 / (h_conv(world, wind_ms) + world.c["h_rad"] * (1 - reflect))
    resistance = clo * world.c["clo_r"] + added_r + air_r
    return world.c["body_area_m2"] * (world.c["skin_temp_c"] - ambient_c) / resistance


def cold_layers(world, roles, wet):
    added_r = reflect = 0.0
    block = 0.0
    for role, item in roles.items():
        thickness, k = world.item(item, ("layer", "thickness_m")), world.item(item, ("layer", "k"))
        if thickness is None or k is None:
            continue
        coverage = min(1.0, world.item(item, ("layer", "coverage")) or 0.0)
        wet_factor = (world.item(item, ("layer", "wet_factor")) or 1.0) if wet else 1.0
        added_r += coverage * wet_factor * thickness / k
        reflect = max(reflect, coverage * (world.item(item, ("reflect",)) or 0.0))
        block = max(block, coverage * (world.item(item, ("windproof",)) or 0.0))
    return added_r, min(reflect, 0.95), min(block, 0.95)


def run_cold(world, roles, facts):
    ambient = facts.get("ambient_c")
    ambient = 5.0 if ambient is None else ambient
    wind = {"calm": 0.3, "windy": 6.0}.get(facts.get("wind"), 2.0)
    wet = facts.get("wet") == "wet"
    states, drop = [], 0.0
    dt = 1800.0
    capacity = world.c["body_mass_kg"] * world.c["body_c"]
    applied = {}
    role_list = list(roles.items())
    for step in range(STEPS + 1):
        if step < len(role_list):
            applied[role_list[step][0]] = role_list[step][1]
        added_r, reflect, block = cold_layers(world, applied, wet)
        loss = body_heat_loss_w(world, ambient, wind * (1 - block), added_r, reflect)
        rest = world.c["metabolic_w"]
        make = rest * (world.c["shiver_factor"] if drop > 0.3 else 1.0)
        states.append({"t": step, "ambient": ambient, "wind": wind, "wet": float(wet), "added_r": added_r, "loss_w": loss, "drop_c": drop, "applied": len(applied), "ok": drop < HOLD_LIMIT_DROP_C})
        drop = max(0.0, drop + (loss - make) * dt / capacity)
    holds = drop < HOLD_LIMIT_DROP_C
    reason = None if holds else f"Body heat loss of about {states[-1]['loss_w']:.0f} W outruns what the body makes; core temperature falls about {min(drop, 9):.0f} °C in six hours."
    return states, holds, reason


# ---- leak ---------------------------------------------------------------------

def hoop_n_per_cm(pressure_pa, radius_cm):
    """Thin-wall hoop tension per unit length of tube: p r, from sigma = p d / (2 t)."""
    return pressure_pa * (radius_cm / 100.0) / 100.0


def capacity_n_per_cm(world, item):
    per_cm = world.item(item, ("strength_n_per_cm",))
    if per_cm is not None:
        return per_cm * world.c["wraps"]
    total = world.item(item, ("strength_total_n",))
    # A band or tie acts over about 1 cm of hose, twice, once on each side.
    return 2 * total if total is not None else 0.0


def run_leak(world, roles, facts, engine_running):
    ambient = facts.get("ambient_c")
    ambient = 25.0 if ambient is None else ambient
    wrap, tension, seal = roles.get("wrap"), roles.get("create_tension"), roles.get("seal_low_pressure")
    full_pressure = world.c["cap_psi"] * PSI_TO_PA
    radius = world.c["hose_radius_cm"]
    seal_factor = 1.0
    for item in (seal, wrap):
        if item:
            value = world.item(item, ("seal_factor",))
            seal_factor = min(seal_factor, value if value is not None else 1.0)
    area = world.c["split_area_mm2"] * 1e-6 * seal_factor
    capacity = capacity_n_per_cm(world, tension) if tension else 0.0
    lost_m3 = 0.0
    states, failed = [], None
    volume = world.c["coolant_l"] / 1000.0
    dt = 150.0
    for step in range(STEPS + 1):
        progress = min(1.0, step / 6.0) if engine_running else 0.0
        temp = ambient + (world.c["run_temp_c"] - ambient) * progress
        pressure = full_pressure * progress
        load = hoop_n_per_cm(pressure, radius)
        states.append({"t": step, "temp_c": temp, "pressure_pa": pressure, "hoop_n_cm": load, "capacity_n_cm": capacity, "lost_share": lost_m3 / volume, "ambient": ambient})
        if failed is None:
            for item in (x for x in (wrap, tension, seal) if x):
                limit = world.limit(item)
                if limit is not None and temp > limit:
                    failed = f"{item} passes its limit of about {T.limits()[T.item_key(item)]['max_service']['value_c']} °C once the coolant reaches running temperature, about {physics()['constants']['run_temp_c']['value']} °C (assumed)."
                    break
            if failed is None and load > capacity:
                failed = f"The hose pushes outward with about {load:.0f} N per cm, and the wrap holds about {capacity:.0f}."
        states[-1]["ok"] = failed is None
        lost_m3 += world.c["cd"] * area * math.sqrt(2 * pressure / 1000.0) * dt
        if failed is None and lost_m3 / volume > COOLANT_LOSS_LIMIT:
            failed = "Too much coolant escapes through the seal."
    return states, failed is None, failed


# ---- strap --------------------------------------------------------------------

def strap_capacity_n(world, roles):
    best = 0.0
    for role in ("fasten", "bind"):
        item = roles.get(role)
        if not item:
            continue
        total = world.item(item, ("strength_total_n",))
        if total is not None:
            knot = world.item(item, ("knot_factor",)) or 1.0
            best = max(best, total * knot)
        per_cm = world.item(item, ("bond_n_per_cm",))
        if per_cm is not None:
            width = world.item(item, ("width_cm",)) or 1.0
            # A tape joint fails by peeling, at about its peel rating across its width, several layers deep.
            best = max(best, per_cm * width * world.c["wraps"])
        cloth = world.item(item, ("strength_n_per_cm",))
        if cloth is not None and per_cm is None:
            best = max(best, cloth * 3)
    return best


def run_strap(world, roles, facts):
    mass = world.c["heavy_load_kg"] if facts.get("load") == "heavy" else world.c["light_load_kg"]
    load = mass * G * world.c["dynamic_factor"] * world.c["strap_share"]
    capacity = strap_capacity_n(world, roles)
    states, failed = [], None
    for step in range(STEPS + 1):
        remaining = capacity * (1 - world.c["fatigue_per_step"]) ** step
        states.append({"t": step, "load_n": load, "capacity_n": remaining, "mass_kg": mass})
        if failed is None and remaining < load:
            failed = f"The joint holds about {remaining:.0f} N and the moving load reaches about {load:.0f} N."
        states[-1]["ok"] = failed is None
    return states, failed is None, failed


# ---- one call -----------------------------------------------------------------

def run(problem_class, roles, facts, world=None, engine_running=False):
    world = world or World()
    if problem_class == "cold_exposure":
        return run_cold(world, roles, facts)
    if problem_class == "fluid_leak":
        return run_leak(world, roles, facts, engine_running)
    if problem_class == "broken_strap":
        return run_strap(world, roles, facts)
    return None


def _share(problem_class, roles, facts, seed, engine_running=False, worlds=WORLDS):
    rng = random.Random(seed)
    holds, reasons = 0, {}
    for _ in range(worlds):
        _, ok, reason = run(problem_class, roles, facts, World(rng), engine_running)
        holds += ok
        if reason:
            key = reason.split(" once the")[0] if "passes its limit" in reason else reason.split(",")[0]
            reasons.setdefault(key, []).append(reason)
    top = max(reasons.values(), key=len)[0] if reasons else None
    return holds / worlds, top


def assess(problem_class, roles, facts):
    """Share of simulated worlds in which a plan holds, under declared uncertainty. None if outside the model."""
    if problem_class not in ("cold_exposure", "fluid_leak", "broken_strap"):
        return None
    seed = zlib.crc32(json.dumps([problem_class, sorted(roles.items()), sorted((k, str(v)) for k, v in facts.items())]).encode())
    assumed = _assumed_share(roles)
    if problem_class == "fluid_leak":
        off, off_reason = _share(problem_class, roles, facts, seed, False)
        running, run_reason = _share(problem_class, roles, facts, seed + 1, True)
        return {"share": running, "scenarios": {"engine off and cool": off, "engine running": running}, "main_failure": run_reason or off_reason, "assumed_share": assumed}
    share, reason = _share(problem_class, roles, facts, seed)
    return {"share": share, "scenarios": {"as described": share}, "main_failure": reason, "assumed_share": assumed}


def _assumed_share(roles):
    """How much of what this plan's items contribute rests on assumed values."""
    total = assumed = 0
    def walk(entry):
        nonlocal total, assumed
        if isinstance(entry, dict) and "status" in entry:
            total += 1
            assumed += entry["status"] == "assumed"
        elif isinstance(entry, dict):
            for value in entry.values():
                walk(value)
    for item in set(roles.values()):
        walk(physics()["items"].get(T.item_key(item), {}))
    return assumed / total if total else 1.0


# ---- outside checks -----------------------------------------------------------

MPH = 0.44704
WIND_HEIGHT_FACTOR = 2 / 3  # NWS: wind reported at 10 m is reduced to face height.
WALKING_MPH = 3.0  # NWS: the calm reference is a walking speed of about 3 mph.


def equivalent_temp_f(temp_f, wind_mph, world=None):
    """Temperature at walking speed giving the same bare-skin heat flux as this temperature and wind."""
    world = world or World()
    temp_c = (temp_f - 32) * 5 / 9
    def flux(t_c, mph):
        air = 1.0 / (h_conv(world, mph * MPH * WIND_HEIGHT_FACTOR) + world.c["h_rad"])
        return (world.c["skin_temp_c"] - t_c) / (world.c["tissue_r"] + air)
    target = flux(temp_c, wind_mph)
    air_ref = 1.0 / (h_conv(world, WALKING_MPH * MPH) + world.c["h_rad"])
    t_eq = world.c["skin_temp_c"] - target * (world.c["tissue_r"] + air_ref)
    return t_eq * 9 / 5 + 32


def nws_wind_chill_f(temp_f, wind_mph):
    speed = wind_mph ** 0.16
    return 35.74 + 0.6215 * temp_f - 35.75 * speed + 0.4275 * temp_f * speed


def outside_checks():
    world = World()
    errors = []
    for temp_f in range(-20, 45, 5):
        for wind_mph in range(5, 65, 5):
            errors.append(equivalent_temp_f(temp_f, wind_mph, world) - nws_wind_chill_f(temp_f, wind_mph))
    rmse = math.sqrt(sum(e * e for e in errors) / len(errors))
    area = world.c["body_area_m2"]
    dry = body_heat_loss_w(world, 21.0, 0.1, base_clo=1.0) / area
    share = dry / 58.0
    # Worked example: 1000 kPa, d 0.3 m, t 0.001 m gives 150 MPa. Hoop load per width is sigma t.
    hoop = hoop_n_per_cm(1000e3, 15.0) * 100.0 / 0.001 / 1e6
    return {"nws_wind_chill": {"rmse_f": rmse, "max_error_f": max(abs(e) for e in errors), "mean_error_f": sum(errors) / len(errors), "n": len(errors), "limit_f": 6.0, "passes": rmse <= 6.0},
            "clo_comfort": {"dry_loss_w_m2": dry, "share_of_58": share, "low": 0.6, "high": 1.1, "passes": 0.6 <= share <= 1.1},
            "hoop_example": {"computed_mpa": hoop, "published_mpa": 150.0, "passes": abs(hoop - 150.0) / 150.0 <= 0.01}}
