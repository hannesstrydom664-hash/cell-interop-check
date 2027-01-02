# cell-interop-check

Zero-dependency, stdlib-only Python 3.10+ host-side verification harnesses and deterministic artifact custody tools.

Built for reproducible verification without external packages, virtual environments, or network calls.

> **PASS ≠ ACCEPT.** A green test run or cryptographic `MATCH` confirms only the declared check on the inspected inputs. It does not confer human acceptance or guarantee complete system correctness.

## Quick Start

```bash
python3 -m unittest discover -s tests -v
```

No `pip install` required. Every module uses only the Python standard library.

## Repository Layout

### Tools (`tools/`)
- `tools/diff_caps.py` — Layer 0 capability manifest diff tool.
- `tools/seal_manifest.py` — Deterministic SHA-256 directory inventory sealer and fail-closed verifier (`akube-custody-v1`).

### Tests (`tests/`)
- `tests/test_diff_caps.py` — Capability manifest diff verification.
- `tests/test_link_recovery.py` — Link recovery invariants.
- `tests/test_mib_smooth_retry.py` — MIB smooth retry checks.
- `tests/test_nr_ss0_table.py` — NR SS0 table verification (exact `Fraction` `M` factors).
- `tests/test_plmn_hygiene.py` — PLMN hygiene checks.
- `tests/test_profile_nomodem_cell.py` — Profile conformance checks.
- `tests/test_retx_gate.py` — Retransmission gate, queue/epoch fencing, and decoder bounds.
- `tests/test_rlc_am_and_wraparound.py` — RLC AM and sequence wraparound checks.
- `tests/test_search_shift_and_jitter.py` — Search shift and jitter checks.
- `tests/test_seal_manifest.py` — Regression suite for `tools/seal_manifest.py` (29 test cases).

## Artifact Custody (`tools/seal_manifest.py`)

Single-file SHA-256 directory sealer and fail-closed verifier. Requires Python 3.10+ and POSIX descriptor-relative filesystem support (`dir_fd`, `O_DIRECTORY`, `O_NOFOLLOW`, `O_NONBLOCK`).

### Usage

```bash
# Generate a standard sha256sum-compatible baseline
python3 -IB tools/seal_manifest.py seal payload --out checksums.txt

# Generate a deterministic akube-custody-v1 JSON envelope
python3 -IB tools/seal_manifest.py seal payload --out baseline.json --json

# Verify strictly (fails on missing, modified, extra, or unsafe files)
python3 -IB tools/seal_manifest.py verify payload --manifest baseline.json

# Verify with extra regular files permitted (weakens coverage; not for strict custody)
python3 -IB tools/seal_manifest.py verify payload --manifest baseline.json --allow-extra
```

### Custody States (`akube-custody-v1`)

| State | Meaning |
| --- | --- |
| `SEALED` | Baseline manifest generated (no verification has occurred yet) |
| `MATCH` | Verification succeeded against the inspected tree |
| `FAIL` | Mismatch, missing/extra file, unsafe path/object, or operational error |
| `ACCEPT` | Explicit human decision only (`human_signoff` remains `null` in generated manifests) |

### Exit Codes

- `0` — requested operation succeeded (`SEALED` or `MATCH`).
- `1` — verification mismatch, malformed input, missing file, unsafe object, or operational error.
- `2` — CLI usage / argument error.

### Scope & Defaults

- Default exclusions: `.git`, `__pycache__`, `.pytest_cache`, `.DS_Store`. Repeat `--exclude` on both commands to replace defaults.
- Empty directories are ignored.
- Manifest input/output is capped at 16 MiB; file hashing streams in 64 KiB blocks.
- Output uses a flushed temporary file and same-directory atomic replacement (with best-effort parent directory `fsync`).
- Note: Re-sealing to an existing compatible manifest path replaces it (including across text/JSON formats). Keep trusted baselines protected independently.

### Known Limits

- Requires a stable, trusted filesystem during sealing and verification.
- Does not provide a point-in-time snapshot, authentication, permissions/timestamp/ownership coverage, or provenance of the manifest itself.
- An actor able to replace both the payload files and the manifest can obtain a `MATCH`.

## License

MIT License. Owner / Maintainer: Hannes Strydom (`@ItsMeHannes`).
