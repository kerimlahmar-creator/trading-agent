"""Risk modes (risk_modes.yaml): named overrides on mandate.yaml and strategy.yaml. A mode can build on
another with `base: <mode>`; its own overrides are applied after the base mode's.

Experiments (the `experiments:` section) are rule sets that are backtested but never traded. They load like modes
(load_params / load_mandate / --mode <name>), are left out of modes(), and can't be made `active`.

    from modes import active_mode, mode_info, modes
    load_mandate("riskx2"), load_params("riskx2")   # see mandate.py / strategy.py
"""
import copy
from pathlib import Path

import yaml

MODES_PATH = Path(__file__).with_name("risk_modes.yaml")


def _load(path=MODES_PATH):
    if not path.exists():
        return {"active": "standard", "modes": {"standard": {"version": "", "label": "Standard"}}}
    return yaml.safe_load(path.read_text())


def _defined(cfg):
    """Every rule set that can be loaded: modes, then experiments."""
    return {**cfg["modes"], **(cfg.get("experiments") or {})}


def active_mode(path=MODES_PATH):
    cfg = _load(path)
    if cfg["active"] not in cfg["modes"]:
        raise ValueError(f"active: {cfg['active']!r} is not a mode in risk_modes.yaml (experiments can't trade)")
    return cfg["active"]


def active_history(path=MODES_PATH):
    """(active mode, the date it took over, the mode before it) as recorded in risk_modes.yaml."""
    cfg = _load(path)
    return cfg["active"], cfg.get("active_since"), cfg.get("previous_active")


def modes(path=MODES_PATH):
    """{name: {version, label, description, ...}} for every defined mode (experiments excluded)."""
    return _load(path)["modes"]


def experiments(path=MODES_PATH):
    """{name: {...}} for every experiment: rule sets that are backtested, never traded."""
    return _load(path).get("experiments") or {}


def mode_info(mode=None, path=MODES_PATH):
    cfg = _load(path)
    name = mode or active_mode(path)
    defined = _defined(cfg)
    if name not in defined:
        raise ValueError(f"unknown risk mode {name!r}; defined: {', '.join(defined)}")
    return {"name": name, **defined[name]}


def merge(base, overrides):
    """Deep-merge overrides into a copy of base: dicts merge key by key, everything else is replaced."""
    out = copy.deepcopy(base)
    for k, v in (overrides or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _chain(name, cfg, seen=()):
    """The mode's overrides preceded by those of the mode it builds on (`base:`), recursively."""
    if name in seen:
        raise ValueError(f"risk mode {name!r} has a circular base")
    info = _defined(cfg)[name]
    return (_chain(info["base"], cfg, seen + (name,)) if info.get("base") else []) + [info]


def apply(base, mode, section, path=MODES_PATH):
    """base with the given mode's `section` overrides ('mandate' or 'strategy') applied, after those of any
    mode it builds on (`base: <mode>` in risk_modes.yaml)."""
    info = mode_info(mode, path)
    out = base
    for layer in _chain(info["name"], _load(path)):
        out = merge(out, layer.get(section))
    out = copy.deepcopy(out) if out is base else out
    out["_mode"] = {"name": info["name"], "version": info.get("version"), "label": info.get("label", info["name"])}
    return out
