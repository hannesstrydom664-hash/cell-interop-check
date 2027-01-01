#!/usr/bin/env python3
"""Conservative capability manifest diff for host-only CI checks."""

import argparse
import json
import sys

FREQ_EPS = 0.001  # MHz


def load_manifest(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def validate_minimal(m: dict, label: str) -> None:
    for k in ("schema_version", "repo", "role", "provenance", "radio", "identity", "auth"):
        if k not in m:
            raise SystemExit(f"{label}: missing required field '{k}'")
    p = m["provenance"]
    for k in ("source_commit", "source_paths", "extraction", "verified_date"):
        if k not in p:
            raise SystemExit(f"{label}: provenance missing '{k}'")
    if not p["source_commit"] or p["source_commit"] == "UPDATE_WITH_EXACT_SHA":
        raise SystemExit(f"{label}: provenance.source_commit is a placeholder; pin the exact SHA")
    for k in ("rat", "bands", "duplex", "bandwidth_mhz", "scs_khz"):
        if k not in m["radio"]:
            raise SystemExit(f"{label}: radio missing '{k}'")


def check_schema_version(left: dict, right: dict) -> None:
    if left["schema_version"] != right["schema_version"]:
        raise SystemExit(
            f"schema_version mismatch: {left['schema_version']} != {right['schema_version']}"
        )


def fmt_prov(m: dict) -> str:
    p = m["provenance"]
    return f"{m['repo']}@{p['source_commit']} ({p['extraction']}: {', '.join(p['source_paths'])})"


def _in_list(freq, lst) -> bool:
    if freq is None or not lst:
        return False
    return any(abs(freq - f) <= FREQ_EPS for f in lst)


def diff_manifests(a: dict, b: dict):
    hard, soft = [], []

    def emit(bucket, severity, code, detail):
        bucket.append({
            "severity": severity, "code": code, "detail": detail,
            "left": fmt_prov(a), "right": fmt_prov(b),
        })

    ra, rb = a["radio"], b["radio"]

    # HARD
    if ra["rat"] != rb["rat"]:
        emit(hard, "HARD", "RAT_MISMATCH", f"{ra['rat']} != {rb['rat']}")
    if ra["duplex"] != rb["duplex"]:
        emit(hard, "HARD", "DUPLEX_MISMATCH", f"{ra['duplex']} != {rb['duplex']}")
    if ra["scs_khz"] != rb["scs_khz"]:
        emit(hard, "HARD", "SCS_MISMATCH", f"{ra['scs_khz']} kHz != {rb['scs_khz']} kHz")
    if abs(ra["bandwidth_mhz"] - rb["bandwidth_mhz"]) > 0.001:
        emit(hard, "HARD", "BANDWIDTH_MISMATCH",
             f"{ra['bandwidth_mhz']} MHz != {rb['bandwidth_mhz']} MHz")
    ba, bb = set(ra["bands"]), set(rb["bands"])
    if ba and bb and not (ba & bb):
        emit(hard, "HARD", "BAND_DISJOINT", f"{sorted(ba)} vs {sorted(bb)}")
    if ra["duplex"] == "TDD" and rb["duplex"] == "TDD":
        ta, tb = ra.get("tdd_config"), rb.get("tdd_config")
        if ta is not None and tb is not None and ta != tb:
            emit(hard, "HARD", "TDD_CONFIG_MISMATCH", f"config {ta} != config {tb}")
    sra, srb = ra.get("sample_rate_msps"), rb.get("sample_rate_msps")
    if sra is not None and srb is not None and abs(sra - srb) > 0.001:
        emit(hard, "HARD", "SAMPLE_RATE_MISMATCH", f"{sra} Msps != {srb} Msps")

    # SOFT
    if a["role"] == b["role"]:
        emit(soft, "SOFT", "ROLE_NOT_PAIRED",
             f"both roles are '{a['role']}'; expected one ue and one enb")
    if sra is None or srb is None:
        emit(soft, "SOFT", "SAMPLE_RATE_UNSPECIFIED",
             f"left={sra!r} right={srb!r}; declare sample_rate_msps to make Layer-1 alignment checkable")
    if _in_list(ra.get("center_freq_mhz"), rb.get("default_scan_skips_mhz", [])):
        emit(soft, "SOFT", "DEFAULT_SCAN_SKIPS_PEER_FREQ",
             f"{b['repo']} default scan skips {ra['center_freq_mhz']} MHz (= {a['repo']} center freq)")
    if _in_list(rb.get("center_freq_mhz"), ra.get("default_scan_skips_mhz", [])):
        emit(soft, "SOFT", "DEFAULT_SCAN_SKIPS_PEER_FREQ",
             f"{a['repo']} default scan skips {rb['center_freq_mhz']} MHz (= {b['repo']} center freq)")
    cfa, cfb = ra.get("center_freq_mhz"), rb.get("center_freq_mhz")
    if cfa is not None and cfb is not None and abs(cfa - cfb) > FREQ_EPS:
        emit(soft, "SOFT", "CENTER_FREQ_MISMATCH", f"{cfa} MHz != {cfb} MHz")
    if a["auth"]["representation"] != b["auth"]["representation"]:
        emit(soft, "SOFT", "AUTH_REPRESENTATION_DIFF",
             f"{a['auth']['representation']} vs {b['auth']['representation']} "
             f"(incompatible by design; a join key must be defined)")
    for side, m in (("left", a), ("right", b)):
        if m["identity"].get("plmn") is None:
            emit(soft, "SOFT", "PLMN_UNSPECIFIED",
                 f"{side} ({m['repo']}): PLMN not declared; cross-repo attach cannot be verified")

    return hard, soft


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Diff two cell_caps_v0.1 JSON manifests.")
    ap.add_argument("left")
    ap.add_argument("right")
    ap.add_argument("--jsonl", action="store_true")
    ap.add_argument("--fail-on-hard", action="store_true",
                    help="Exit non-zero if any HARD mismatch is found (CI gating)")
    args = ap.parse_args(argv)

    left = load_manifest(args.left)
    right = load_manifest(args.right)
    validate_minimal(left, args.left)
    validate_minimal(right, args.right)
    check_schema_version(left, right)

    hard, soft = diff_manifests(left, right)

    if args.jsonl:
        for item in hard + soft:
            print(json.dumps(item))
    else:
        print(f"LEFT:  {fmt_prov(left)}")
        print(f"RIGHT: {fmt_prov(right)}\n")
        for label, bucket in (
            ("HARD MISMATCHES (cannot be bridged by config)", hard),
            ("SOFT MISMATCHES (override/translation required)", soft),
        ):
            print(f"=== {label} ({len(bucket)}) ===")
            for item in bucket:
                print(f"  [{item['code']}] {item['detail']}")
            if not bucket:
                print("  (none)")
            print()

    return 1 if (args.fail_on_hard and hard) else 0


if __name__ == "__main__":
    sys.exit(main())
    
