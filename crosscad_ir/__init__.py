"""CrossCAD-IR: MechDog cross-CAD feature-graph exchange contract package (MIT)."""

from __future__ import annotations

from crosscad_ir import baseline, codes, conformance, edit_trial, evidence, export_verify, matrix, package, profiles, units
from crosscad_ir.export_verify import verify_export
from crosscad_ir.normalize import normalize
from crosscad_ir.package import PackageReport, verify_package
from crosscad_ir.profiles import PROFILES_SUPPORTED
from crosscad_ir.validate import ValidationReport, validate

__version__ = "1.4.5"

__all__ = [
    "PROFILES_SUPPORTED",
    "PackageReport",
    "ValidationReport",
    "__version__",
    "baseline",
    "codes",
    "conformance",
    "edit_trial",
    "evidence",
    "export_verify",
    "matrix",
    "normalize",
    "package",
    "profiles",
    "units",
    "validate",
    "verify_export",
    "verify_package",
]
