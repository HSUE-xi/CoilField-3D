"""Fixed-volume magnetic uniformity and deterministic coil-spacing studies."""

from .core import evaluate_uniformity, optimize_spacing, sample_sphere
from .study import StudySettings, run_spacing_study, study_files, study_zip

__all__ = ["sample_sphere", "evaluate_uniformity", "optimize_spacing",
           "StudySettings", "run_spacing_study", "study_files", "study_zip"]
