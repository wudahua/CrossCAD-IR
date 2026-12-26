---
name: L3 Evidence Submission Guide
about: How to submit live CAD conformance evidence JSON
labels: ["area:evidence"]
---

To submit L3 real-machine conformance evidence:

1. Generate a `crosscad-evidence/1` JSON file on the live CAD host (see `spec/CONFORMANCE.md`).
2. Save it under `evidence/<target_cad>/<YYYYMMDD>-<fixture_id>-<source>_to_<target>.json`.
3. Run `crosscad-ir evidence verify evidence/` locally.
4. Open a PR directly with the JSON file; `evidence-check.yml` will validate schema, fixture SHA-256, and metric self-consistency automatically.
