"""Portable names derived solely from the settings of completed results."""

from dataclasses import asdict
from hashlib import sha256
import json


def _number(value):
    return format(value, ".8g")


def _tag(settings):
    payload = json.dumps(asdict(settings), sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()[:12]


def preview_filename(settings, extension):
    """Readable parameters plus a tag covering every preview setting."""
    if extension not in ("html", "json"):
        raise ValueError("preview extension must be html or json")
    stem = (f"coil_{settings.mode}_R{_number(settings.radius_m*100)}cm"
            f"_I{_number(settings.current_A)}A_N{settings.turns}")
    if settings.mode == "pair":
        stem += f"_d{_number(settings.spacing_m*100)}cm"
    return f"{stem}_seg{settings.segments}_{_tag(settings)}.{extension}"


def study_filename(settings, best_ratio):
    """Name a study using its own settings, independently of preview inputs."""
    return (f"coil_study_R{_number(settings.radius_m*100)}cm"
            f"_I{_number(settings.current_A)}A_N{settings.turns}"
            f"_aR{_number(settings.sphere_radius_ratio)}"
            f"_dR{_number(settings.ratio_min)}-{_number(settings.ratio_max)}"
            f"_best{_number(best_ratio)}_g{settings.grid_n}_seg{settings.segments}"
            f"_{_tag(settings)}.zip")
