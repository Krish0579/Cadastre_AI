"""Import + pipeline smoke test for CadastreAI Enterprise.

Run: .venv/bin/python smoke_test.py
"""

import sys

sys.path.insert(0, ".")

from cadastre_core.services.ai import detect_features  # noqa: E402
from cadastre_core.services.data import demo_parcels, demo_structures  # noqa: E402
from cadastre_core.services.docs import verify_hash  # noqa: E402
from cadastre_core.services.geo import encroachments, topology  # noqa: E402

parcels = demo_parcels()
structures = demo_structures()
print("parcels", len(parcels))
print("structures", len(structures))
print("topology", topology(parcels))
enc = encroachments(parcels, structures)
print("encroachments", len(enc))
_, summary = detect_features(parcels, structures)
print(summary.to_string(index=False))
print("deed digest sample", verify_hash({"parcel_id": "smoke"})[:12])
print("IMPORT SMOKE TEST: PASS")
