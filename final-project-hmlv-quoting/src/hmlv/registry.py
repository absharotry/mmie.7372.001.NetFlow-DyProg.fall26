"""Generated parameters (calibration C) and sensitivity scenarios."""
from copy import deepcopy

DEFAULTS = {
    "median_option_hours": 2.0,
    "min_option_hours": 0.1,

    "tiers": ["premium", "standard", "manual"],
    "machine_rate": {"premium": (90.0, 130.0), "standard": (45.0, 70.0), "manual": (25.0, 40.0)},  # $/h
    "setup_hours": {"premium": 1.5, "standard": 1.0, "manual": 0.5},
    "attended_share": {"premium": 0.3, "standard": 0.3, "manual": 1.0},
    "cnc_tiers": ("premium", "standard"),

    "levels": ["novice", "experienced", "expert"],
    "wage": {"novice": 30.0, "experienced": 38.0, "expert": 50.0},  # $/h
    "speed": {"novice": 1.2, "experienced": 1.0, "expert": 0.8},  # scales setup and attended time
    "r_base": {"novice": 0.88, "experienced": 0.94, "expert": 0.98},
    "cv": {"novice": 0.30, "experienced": 0.20, "expert": 0.10},
    "wait_mean": {"novice": 0.0, "experienced": 1.0, "expert": 4.0},  # h
    "shadow_price": {"novice": 0.0, "experienced": 20.0, "expert": 60.0},  # $/operator h
    "no_novice_on": ("premium",),

    "complexity_factors": (1.00, 0.98, 0.96),
    "rho": 0.70,  # reworkable share of failures
    "beta": 1.0,  # rework length / run length
    "r_cap": 0.995,

    "cam_hours": (0.5, 1.5), "cam_rate": 55.0,
    "tool_missing_prob": 0.20, "tool_wait_hours": (24.0, 72.0),

    "move_hours": 0.5, "move_cost": 25.0,
    "same_machine_setup_saving": 0.5,

    "material": (100.0, 300.0),  # $ per start

    "due_factor": 1.3,  # x fastest expected time
    "late_penalty": 50.0,  # $ per late hour
    "alpha": 0.90,
}

SCENARIOS = {
    "A_lower_quality": {"r_base": {"novice": 0.85, "experienced": 0.92, "expert": 0.97}, "rho": 0.60,
                        "complexity_factors": (1.00, 0.97, 0.94)},
    "C_default": {},
    "B_higher_quality": {"r_base": {"novice": 0.90, "experienced": 0.95, "expert": 0.98}, "rho": 0.80,
                         "complexity_factors": (1.00, 0.98, 0.96)},
}


def params(**overrides):
    p = deepcopy(DEFAULTS)
    for k, v in overrides.items():
        if k not in p:
            raise KeyError(f"unknown parameter {k}")
        p[k] = v
    return p
