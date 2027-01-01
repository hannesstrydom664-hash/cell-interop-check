import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import diff_caps


def _base_manifest(repo="node_a", plmn="65501", auth_rep="imsi"):
    return {
        "schema_version": "0.1",
        "repo": repo,
        "identity": {"plmn": plmn},
        "auth": {"representation": auth_rep},
    }


def test_diff_manifests_identical_clean():
    left = _base_manifest(repo="left")
    right = _base_manifest(repo="right")
    hard, soft = diff_caps.diff_manifests(left, right)
    assert hard == []
    assert soft == []


def test_diff_manifests_auth_representation_soft_mismatch():
    left = _base_manifest(repo="left", auth_rep="imsi")
    right = _base_manifest(repo="right", auth_rep="msisdn")
    hard, soft = diff_caps.diff_manifests(left, right)
    codes = {item["code"] for item in soft}
    assert "AUTH_REPRESENTATION_DIFF" in codes


def test_diff_manifests_plmn_unspecified_soft_mismatch():
    left = _base_manifest(repo="left", plmn=None)
    right = _base_manifest(repo="right", plmn="65501")
    hard, soft = diff_caps.diff_manifests(left, right)
    codes = {item["code"] for item in soft}
    assert "PLMN_UNSPECIFIED" in codes
