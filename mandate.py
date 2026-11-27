"""Load and sanity-check mandate.yaml.

Later steps import load_mandate() so every limit comes from one file.
Run directly to validate:  python mandate.py
"""
import sys
from pathlib import Path

import yaml

import modes as risk_modes

MANDATE_PATH = Path(__file__).with_name("mandate.yaml")
MODES = {"recommend_only", "paper", "live"}


def load_mandate(mode=None, path=MANDATE_PATH):
    """mandate.yaml with a risk mode's overrides applied (risk_modes.yaml). mode=None: the active mode."""
    with open(path) as f:
        return risk_modes.apply(yaml.safe_load(f), mode, "mandate")


def find_todos(node, prefix=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from find_todos(v, f"{prefix}{k}.")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from find_todos(v, f"{prefix}{i}.")
    elif node == "TODO":
        yield prefix.rstrip(".")


def validate(m):
    """Return (errors, warnings). Errors mean the rules contradict each other."""
    errors, warnings = [], []
    pf, risk = m["portfolio"], m["risk"]
    size, pos = pf["position_size"], pf["positions"]
    invested = 1 - pf["cash"]["target"]

    todos = list(find_todos(m))
    if todos:
        (errors if m["account"]["mode"] == "live" else warnings).append(
            f"Unfilled TODO fields: {', '.join(todos)}"
        )
    if m["account"]["mode"] not in MODES:
        errors.append(f"account.mode must be one of {sorted(MODES)}")

    if pos["min"] * size["max_weight"] < invested:
        errors.append(
            f"{pos['min']} positions x {size['max_weight']:.0%} max can't reach "
            f"{invested:.0%} invested"
        )
    if pos["max"] * size["min_weight"] > 1:
        errors.append("positions.max x min_weight exceeds 100%")
    if not size["min_weight"] <= size["default_weight"] <= size["max_weight"]:
        errors.append("default_weight must sit between min_weight and max_weight")
    if size["drift_trim_threshold"] < size["max_weight"]:
        errors.append("drift_trim_threshold must be >= max_weight")
    if pf["sector"]["max_weight"] * pf["sector"]["min_sectors"] < invested:
        errors.append("sector caps x min_sectors can't reach the invested target")

    days = m["horizon"].get("tranche_days")
    if days is not None:
        if not days or days != sorted(set(days)) or not all(isinstance(d, int) and 1 <= d <= 20 for d in days):
            errors.append("horizon.tranche_days must be ascending, distinct trading days between 1 and 20")
        # Tranched modes trade live through tranche_ledger.py (since 2026-10-01); nothing to warn about.

    ladder = [step["at"] for step in risk["drawdown_ladder"]]
    if ladder != sorted(ladder):
        errors.append("drawdown_ladder levels must be ascending")
    if ladder and ladder[-1] > risk["max_drawdown_hard"]:
        errors.append("drawdown_ladder goes past max_drawdown_hard")
    if risk["position_stop_loss"] >= risk["max_drawdown_hard"]:
        warnings.append("position stop-loss is as wide as the portfolio hard limit")

    worst_single = size["drift_trim_threshold"] * risk["position_stop_loss"]
    if worst_single > 0.03:
        warnings.append(
            f"One position hitting its stop costs up to {worst_single:.1%} of the portfolio"
        )

    obj = m["objectives"]
    if obj["benchmark"] not in obj["grading"]["benchmarks"]:
        errors.append(f"objectives.benchmark {obj['benchmark']} is not one of the grading benchmarks")
    exp_dd = obj.get("expectation", {}).get("worst_drawdown")
    if exp_dd is not None and -exp_dd > risk["max_drawdown_hard"] + 1e-9:
        warnings.append(f"expected worst drawdown {exp_dd:.0%} is past the {risk['max_drawdown_hard']:.0%} hard limit")
    return errors, warnings


if __name__ == "__main__":
    failed = False
    active = risk_modes.active_mode()
    for name in risk_modes.modes():
        errors, warnings = validate(load_mandate(name))
        print(f"[{name}{' (active)' if name == active else ''}]")
        for w in warnings:
            print(f"WARN  {w}")
        for e in errors:
            print(f"ERROR {e}")
        if not errors:
            print("Mandate is internally consistent.")
        failed |= bool(errors)
    sys.exit(1 if failed else 0)
