"""Generate portable SI data and validate the circular-coil axis solution.

Run from the repository root: python -m examples.validate_single_coil
Only versions, physical parameters and computed data are written to results;
no machine names, usernames, environment dumps or absolute paths are saved.
"""

import csv
from dataclasses import asdict
import json
from pathlib import Path
import platform

import numpy as np

from src.physics import Coil, calculate_field


def main():
    coil = Coil(0.1, 1.0, 100, (0.0, 0.0, 0.0))
    z = np.linspace(-2*coil.radius_m, 2*coil.radius_m, 41)
    points = np.column_stack((0*z, 0*z, z))
    # Independent continuous circular-loop formula (not polygon quadrature).
    mu0 = 4*np.pi*1e-7
    analytic = (mu0*coil.turns*coil.current_A*coil.radius_m**2
                / (2*(coil.radius_m**2 + z**2)**1.5))
    center_analytic = mu0*coil.turns*coil.current_A / (2*coil.radius_m)
    convergence = []
    fields = {}
    for segments in (90, 180, 360, 720):
        field = calculate_field(points, [coil], segments=segments)
        fields[segments] = field
        relative = np.abs((field[:, 2]-analytic)/analytic)
        transverse = np.linalg.norm(field[:, :2], axis=1) / center_analytic
        convergence.append({
            "segments": segments,
            "max_relative_error_Bz": float(relative.max()),
            "max_transverse_over_center": float(transverse.max()),
            "center_Bz_T": float(field[20, 2]),
        })
    standard = convergence[2]
    if standard["max_relative_error_Bz"] >= 0.005:
        raise RuntimeError("Axis relative error exceeds the 0.5 percent target")
    if standard["max_transverse_over_center"] >= 1e-6:
        raise RuntimeError("Axis transverse residual exceeds the target")
    if not all(a["max_relative_error_Bz"] > b["max_relative_error_Bz"]
               for a, b in zip(convergence, convergence[1:])):
        raise RuntimeError("Segment refinement did not reduce axis error")

    output = Path("results")
    output.mkdir(exist_ok=True)
    with (output / "single_coil_axis.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["x_m", "y_m", "z_m", "Bx_T", "By_T", "Bz_T",
                         "analytic_Bz_T", "relative_error_Bz"])
        for point, field, reference in zip(points, fields[360], analytic):
            writer.writerow([*point, *field, reference, abs((field[2]-reference)/reference)])
    with (output / "single_coil_convergence.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(convergence[0]))
        writer.writeheader()
        writer.writerows(convergence)
    parameters = {
        "coil": asdict(coil), "axis_z_over_R": [-2, 2], "point_count": 41,
        "segments_tested": [90, 180, 360, 720], "exclusion_m": 1e-4,
        "chunk_size": 256, "mu0_H_per_m": mu0,
        "python_version": platform.python_version(), "numpy_version": np.__version__,
        "method": "closed_polygon_chord_midpoint",
        "analytic_formula": "mu0*N*I*R**2/(2*(R**2+z**2)**1.5)",
        "validation_passed": True,
    }
    (output / "single_coil_parameters.json").write_text(
        json.dumps(parameters, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print("Axis validation: PASS (41 points, 360 segments)")
    print(f"Maximum Bz relative error: {standard['max_relative_error_Bz']:.9e}")
    print(f"Transverse / center field: {standard['max_transverse_over_center']:.9e}")
    for row in convergence:
        print(f"segments={row['segments']}: max relative error="
              f"{row['max_relative_error_Bz']:.9e}")


if __name__ == "__main__":
    main()
