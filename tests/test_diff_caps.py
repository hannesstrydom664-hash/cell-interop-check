import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import diff_caps


def _base_manifest(repo="node_a", role="ue", plmn="65501", auth_rep="imsi"):
    return {
        "schema_version": "0.1",
        "repo": repo,
        "role": role,
        "provenance": {
            "source_commit": "0123456789abcdef",
            "source_paths": ["manifests/example.json"],
            "extraction": "manual",
            "verified_date": "2027-01-01",
        },
        "identity": {"plmn": plmn},
        "auth": {"representation": auth_rep},
        "radio": {
            "rat": "lte",
            "duplex": "FDD",
            "scs_khz": 15,
            "bandwidth_mhz": 5.0,
            "bands": [3],
            "sample_rate_msps": 7.68,
            "center_freq_mhz": 1805.0,
            "default_scan_skips_mhz": [],
        },
    }


def test_diff_manifests_identical_clean():
    left = _base_manifest(repo="left", role="ue")
    right = _base_manifest(repo="right", role="enb")
    hard, soft = diff_caps.diff_manifests(left, right)
    assert hard == []
    assert soft == []


def test_diff_manifests_auth_representation_soft_mismatch():
    left = _base_manifest(repo="left", role="ue", auth_rep="imsi")
    right = _base_manifest(repo="right", role="enb", auth_rep="msisdn")
    hard, soft = diff_caps.diff_manifests(left, right)
    codes = {item["code"] for item in soft}
    assert "AUTH_REPRESENTATION_DIFF" in codes


def test_diff_manifests_plmn_unspecified_soft_mismatch():
    left = _base_manifest(repo="left", role="ue", plmn=None)
    right = _base_manifest(repo="right", role="enb", plmn="65501")
    hard, soft = diff_caps.diff_manifests(left, right)
    codes = {item["code"] for item in soft}
    assert "PLMN_UNSPECIFIED" in codes
