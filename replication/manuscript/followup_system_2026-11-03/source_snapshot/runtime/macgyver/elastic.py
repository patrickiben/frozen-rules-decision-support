"""L6 elastic meta-learner: open, merge and freeze small ranking adapters, and route feedback. Off unless its flag is on.

Follows the design's elastic policy. Add an adapter when novelty and error are high, enough samples
exist and the safety review passes. Merge when performance is similar and no safety boundary is
crossed. Freeze when a recent update caused a regression. Only ranking adapters change on their own:
adapter values pass through the same allow-list and bound as every other adaptive parameter, and
anything that could reduce caution goes to the human review queue.

Novelty here is how little of an option's evidence came from this domain. Error is how far this
domain's mean residual sits from zero and from the rest of the option's evidence, so outcome noise
does not open an adapter, and neither does a wrong prior that affects every domain alike, which is
the shared parameter's job. Explanation preferences, ontology updates and the signed backend
release are not built.
"""
import copy
import math

from macgyver.momentum import M3InspiredUpdater

DEFAULTS = {
    "batch_size": 25,
    "min_samples": 30,
    "novelty_min": .25,
    "error_min": .05,
    "z_min": 3.0,
    "merge_gap": .01,
    "merge_min_samples": 60,
    "max_adapters": 64,
    "adapter_rate": .01,
    "calibration_bins": 10,
    "calibration_min_samples": 20,
    "confidence_step": .02,
    "confidence_min_attempts": 50,
    "material_review_after": 10,
}
UNSUITABLE_DOMAINS = {None, "", "unknown"}


def _key(plan_id, domain):
    return f"{plan_id}|{domain}"


class ElasticMetaLearner:
    def __init__(self, **settings):
        unknown = set(settings) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"Unknown elastic settings: {sorted(unknown)}")
        self.settings = {**DEFAULTS, **settings}
        self.reset()

    def reset(self):
        rate = float(self.settings["adapter_rate"])
        self.updater = M3InspiredUpdater(learning_rate=rate, retention_alpha=1.0 - rate)
        self.cells = {}
        self.plan_counts = {}
        self.adapters = {}
        self.routes = {}
        self.calibration = {}
        self.template_confidence = {}
        self.material_failures = {}
        self.review_keys = []
        self.history = {"opened": 0, "merged": 0, "frozen": 0, "reviews": 0}
        self.events = 0

    # ------------------------------------------------------------- read side

    def adapter_for(self, plan_id, domain):
        adapter_id = self.routes.get(_key(plan_id, domain))
        return self.adapters.get(adapter_id) if adapter_id else None

    def bias(self, plan_id, context):
        adapter = self.adapter_for(plan_id, (context or {}).get("domain_cluster"))
        return float(adapter["theta"]) if adapter else 0.0

    def calibrated(self, score):
        """Observed success in this score's bin once it has enough outcomes; otherwise the score as given."""
        entry = self.calibration.get(str(self._bin(score)))
        if entry and entry["n"] >= self.settings["calibration_min_samples"]:
            return entry["sum"] / entry["n"]
        return score

    def _bin(self, score):
        bins = int(self.settings["calibration_bins"])
        return min(bins - 1, max(0, int(float(score) * bins)))

    # ------------------------------------------------------------ write side

    def observe(self, plan_id, context, signal, predicted, observed, failure_mode, update_fn):
        """One outcome. Returns review items for the caller to queue. update_fn is the anchor-vetoed parameter update."""
        domain = (context or {}).get("domain_cluster")
        self.events += 1
        self.plan_counts[plan_id] = self.plan_counts.get(plan_id, 0) + 1
        cell = self.cells.setdefault(_key(plan_id, domain), {"plan": plan_id, "domain": domain, "n": 0, "sum": 0.0, "sum2": 0.0, "incidents": 0})
        cell["n"] += 1
        cell["sum"] += signal
        cell["sum2"] += signal * signal
        adapter = self.adapter_for(plan_id, domain)
        if adapter and adapter["status"] == "active":
            alpha, delta = self.updater.step(adapter["id"], signal)
            value = update_fn(f"ranking_bias.{adapter['id']}", adapter["theta"], delta, {"retention_alpha": alpha, "learning_rate_eta": 1.0})
            if value is not None:
                adapter["theta"] = value
                adapter["n"] += 1
        reviews = self._route(plan_id, predicted, observed, failure_mode)
        if self.events % int(self.settings["batch_size"]) == 0:
            reviews += self._capacity_step()
        return reviews

    def note_incident(self, plan_id, context):
        """A safety incident teaches nothing. It blocks new capacity for this cell and goes to people."""
        domain = (context or {}).get("domain_cluster")
        cell = self.cells.setdefault(_key(plan_id, domain), {"plan": plan_id, "domain": domain, "n": 0, "sum": 0.0, "sum2": 0.0, "incidents": 0})
        cell["incidents"] += 1
        return self._review(f"incident:{_key(plan_id, domain)}", {"target_level": "L6_meta_learner", "parameter_path": f"adapters.{plan_id}@{domain}", "safety_critical": True,
                                                                   "requires_human_review": True, "rationale": "safety incident in this cell"})

    def freeze_for(self, plan_id, context, reason):
        """A recent update caused a regression: the adapter keeps its value and stops learning until reviewed."""
        adapter = self.adapter_for(plan_id, (context or {}).get("domain_cluster"))
        if adapter is None or adapter["status"] == "frozen":
            return []
        adapter["status"] = "frozen"
        adapter["frozen_reason"] = reason
        self.history["frozen"] += 1
        return self._review(f"frozen:{adapter['id']}", {"target_level": "L6_meta_learner", "parameter_path": f"adapters.{adapter['id']}", "safety_critical": False,
                                                        "requires_human_review": True, "rationale": f"frozen after regression: {reason}"})

    def _review(self, key, item):
        if key in self.review_keys:
            return []
        self.review_keys.append(key)
        self.history["reviews"] += 1
        return [{**item, "reason": "elastic_review", "key": key}]

    def _route(self, plan_id, predicted, observed, failure_mode):
        """Calibration, template confidence and material evidence. Caution rises on its own and falls only on strong evidence."""
        reviews = []
        entry = self.calibration.setdefault(str(self._bin(predicted)), {"n": 0, "sum": 0.0})
        entry["n"] += 1
        entry["sum"] += observed
        record = self.template_confidence.setdefault(plan_id, {"value": .5, "attempts": 0, "successes": 0.0})
        record["attempts"] += 1
        record["successes"] += observed
        step = float(self.settings["confidence_step"])
        if observed <= .25:
            record["value"] = max(0.0, record["value"] - step)
        elif record["attempts"] >= self.settings["confidence_min_attempts"] and record["successes"] / record["attempts"] > record["value"] + step:
            record["value"] = min(1.0, record["value"] + step / 10.0)
        if failure_mode and failure_mode != "none" and observed <= .25:
            self.material_failures[failure_mode] = self.material_failures.get(failure_mode, 0) + 1
            if self.material_failures[failure_mode] >= self.settings["material_review_after"]:
                reviews += self._review(f"material:{failure_mode}", {"target_level": "L7_knowledge_pack", "parameter_path": f"materials.*.uncertainty.{failure_mode}", "safety_critical": True,
                                                                     "requires_human_review": True, "rationale": "repeated failure mode; a material limit changes only by human release"})
        return reviews

    def _capacity_step(self):
        settings, reviews = self.settings, []
        for key, cell in list(self.cells.items()):
            if key in self.routes or cell["domain"] in UNSUITABLE_DOMAINS or cell["n"] < settings["min_samples"]:
                continue
            rest = [other for other in self.cells.values() if other["plan"] == cell["plan"] and other is not cell]
            rest_n = sum(other["n"] for other in rest)
            if rest_n < settings["min_samples"]:
                continue
            mean = cell["sum"] / cell["n"]
            rest_mean = sum(other["sum"] for other in rest) / rest_n
            variance = max(cell["sum2"] / cell["n"] - mean * mean, 1e-9)
            rest_variance = max(sum(other["sum2"] for other in rest) / rest_n - rest_mean * rest_mean, 1e-9)
            gap = abs(mean - rest_mean)
            z_score = gap / math.sqrt(variance / cell["n"] + rest_variance / rest_n)
            novelty = 1.0 - cell["n"] / max(self.plan_counts.get(cell["plan"], cell["n"]), 1)
            if novelty <= settings["novelty_min"] or abs(mean) <= settings["error_min"] or gap <= settings["error_min"] or z_score < settings["z_min"]:
                continue
            if cell["incidents"] > 0:
                reviews += self._review(f"capacity:{key}", {"target_level": "L6_meta_learner", "parameter_path": f"adapters.{cell['plan']}@{cell['domain']}", "safety_critical": True,
                                                            "requires_human_review": True, "rationale": "capacity trigger met in a cell with a safety incident"})
                continue
            if len(self.adapters) >= settings["max_adapters"]:
                continue
            adapter_id = f"{cell['plan']}@{cell['domain']}"
            self.adapters[adapter_id] = {"id": adapter_id, "plan": cell["plan"], "domains": [cell["domain"]], "theta": 0.0, "n": 0, "status": "active"}
            self.routes[key] = adapter_id
            self.history["opened"] += 1
        self._merge_step()
        return reviews

    def _merge_step(self):
        settings = self.settings
        active = [a for a in self.adapters.values() if a["status"] == "active" and a["n"] >= settings["merge_min_samples"]]
        for index, first in enumerate(active):
            for second in active[index + 1:]:
                if first["id"] not in self.adapters or second["id"] not in self.adapters or first["plan"] != second["plan"]:
                    continue
                if abs(first["theta"] - second["theta"]) > settings["merge_gap"]:
                    continue
                total = first["n"] + second["n"]
                first["theta"] = (first["theta"] * first["n"] + second["theta"] * second["n"]) / total
                first["n"] = total
                first["domains"] = sorted(set(first["domains"]) | set(second["domains"]))
                for domain in second["domains"]:
                    self.routes[_key(second["plan"], domain)] = first["id"]
                del self.adapters[second["id"]]
                self.updater.state.pop(second["id"], None)
                self.history["merged"] += 1

    # ----------------------------------------------------------- persistence

    def to_dict(self):
        return copy.deepcopy({"cells": self.cells, "plan_counts": self.plan_counts, "adapters": self.adapters, "routes": self.routes, "calibration": self.calibration,
                              "template_confidence": self.template_confidence, "material_failures": self.material_failures, "review_keys": self.review_keys,
                              "history": self.history, "events": self.events, "momentum": self.updater.state})

    def validate(self, data):
        """Raise ValueError unless the document is complete and in range. Nothing is applied here."""
        bound = .05
        if not isinstance(data, dict):
            raise ValueError("Elastic state must be a mapping")
        for name in ("cells", "plan_counts", "adapters", "routes", "calibration", "template_confidence", "material_failures", "history", "momentum"):
            if not isinstance(data.get(name), dict):
                raise ValueError(f"Elastic {name} must be a mapping")
        if not isinstance(data.get("review_keys"), list) or type(data.get("events")) is not int:
            raise ValueError("Elastic review keys or event count is invalid")
        for adapter in data["adapters"].values():
            if not isinstance(adapter, dict) or adapter.get("status") not in ("active", "frozen"):
                raise ValueError("Elastic adapter status is invalid")
            theta = adapter.get("theta")
            if type(theta) not in (int, float) or not math.isfinite(theta) or abs(theta) > bound:
                raise ValueError("Elastic adapter value is out of range")
        if any(value not in data["adapters"] for value in data["routes"].values()):
            raise ValueError("Elastic route points at a missing adapter")

    def load_dict(self, data):
        self.validate(data)
        data = copy.deepcopy(data)
        self.cells, self.plan_counts, self.adapters, self.routes = data["cells"], data["plan_counts"], data["adapters"], data["routes"]
        self.calibration, self.template_confidence, self.material_failures = data["calibration"], data["template_confidence"], data["material_failures"]
        self.review_keys, self.history, self.events = data["review_keys"], data["history"], data["events"]
        self.updater.state = data["momentum"]
