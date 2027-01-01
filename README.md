# cell-interop-check

Lean, zero-dependency Layer-0 capability manifest diffing and host-side deterministic invariant checks for software-defined and MCU-based cellular implementations (e.g., `jonathanmuller/NoModem`, `ViezeVingertjes/NoModem`, ChipCell).

No radio hardware, ESP32 board, or external Python packages required. Verified locally in Pythonista (Python 3.10) and in GitHub Actions CI.

## Repository Layout

* `schema/cell_caps_v0.1.schema.json` — Layer-0 capability manifest schema (v0.1)
* `tools/diff_caps.py` — Protocol-agnostic capability manifest diff tool (`--json`, `--fail-on-hard`, `FREQ_EPS` tolerance, `ROLE_NOT_PAIRED` enforcement)
* `profiles/nomodem_cell_v0.1.json` — Multi-RAT onboard ESP32-S3 base station profile (`4G`, `3G`, `5G`, `NB-IoT`, Band 1, 10 MHz, `tx_default: "off"`, `shielded_lab_only: true`)
* `tests/` — Host-side invariant harnesses (see below)

## Active Checks

| Test File | Upstream Reference | What It Verifies |
| :--- | :--- | :--- |
| `tests/test_diff_caps.py` | Layer-0 contract | Manifest schema validation, commit SHA checks, `FREQ_EPS` tolerance, and `--fail-on-hard` exit codes |
| `tests/test_retx_gate.py` | `NoModem` #111 / #116 | Fail-closed decoder bounds and 16-slot RLC/HARQ retransmission fencing (including NACK single-send and ACK byte bound) |
| `tests/test_plmn_hygiene.py` | Synthetic fixture hygiene | Rejects real PLMNs (e.g., `260-02`), accepts test PLMNs (`001-01`/`999-*`), and checks 1-port SIB1 coverage (10, 15, 20 MHz) |
| `test_mib_smooth_retry.py` | `NoModem` PR #92 | `mib_decode_smooth_retries()` odd `span` bounds, attempt ordering, and `7/16` FFT reuse budget |
| `tests/test_search_shift_and_jitter.py` | `ViezeVingertjes/NoModem` PR #1 | Whole-MHz tuning / signed offset math (`2120.3` → `2120 MHz`, `+300 kHz` within Nyquist) and `--jitter-ms` bounds (`0..5`) |
| `tests/test_profile_nomodem_cell.py` | `NoModem` Base Station Mode | Fail-closed safety defaults (`tx_default: "off"`, `shielded_lab_only: true`), `cell`↔`cell` rejection, and `onboard` vs `host-sdr` IQ mismatch |
| `test_link_recovery.py` | `NoModem` Roadmap | Fail-closed link recovery, stale-epoch packet fencing, and bounded retry cap (`MAX_RECOVERY_ATTEMPTS = 3`) |

## Quickstart

Run any check directly with Python 3:

```bash
python3 tests/test_diff_caps.py
python3 tests/test_retx_gate.py
python3 tests/test_plmn_hygiene.py
python3 test_mib_smooth_retry.py
python3 tests/test_search_shift_and_jitter.py
python3 tests/test_profile_nomodem_cell.py
python3 test_link_recovery.py
