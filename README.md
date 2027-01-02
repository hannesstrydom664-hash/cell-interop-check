# cell-interop-check

Protocol-agnostic, zero-dependency Layer-0 capability manifest diffs and deterministic host-side invariant checks for cellular/RF interoperability (`4G`, `3G`, `5G`, `NB-IoT`).

Built to verify edge-radio boundaries on the host (stdlib Python only, no hardware required) before flashing or opening RF transmit paths.

## Active Checks

| Check | What it verifies |
| --- | --- |
| `tests/test_diff_caps.py` | Layer-0 capability manifest diff contract against `tools/diff_caps.py` and `schema/cell_caps_v0.1.schema.json` |
| `tests/test_retx_gate.py` | Fail-closed decoder bounds (#111) and 16-slot RLC/HARQ retransmission fencing (#116) |
| `tests/test_plmn_hygiene.py` | Synthetic test-fixture hygiene (rejects real PLMNs like `260-02`, accepts `001-01`/`999-*`) and SIB1 coverage across 10, 15, and 20 MHz |
| `tests/test_mib_smooth_retry.py` | PR #92 contract check for `mib_decode_smooth_retries()` odd `span` bounds, attempt ordering, and 7/16 FFT reuse |
| `tests/test_search_shift_and_jitter.py` | PR #1 frequency-offset math (`round(freq) + tune_offset_mhz`), signed offset, and decimal/unbounded `--jitter-ms` bounds |
| `tests/test_profile_nomodem_cell.py` | Multi-RAT onboard ESP32-S3 base station profile (`profiles/nomodem_cell_v0.1.json`) enforcing `tx_default: "off"` and `shielded_lab_only: true` |
| `tests/test_link_recovery.py` | Fail-closed link recovery, stale-epoch packet fencing, and bounded retry cap (`MAX_RECOVERY_ATTEMPTS = 3`) |
| `tests/test_rlc_am_and_wraparound.py` | LTE SFN 1024 rollover, circular IQ ring-buffer wraparound, RLC AM 16-slot NACK/retx queue limits (PR #116), live Band 2 traces, and fail-closed `status_at` holdoff/overflow fencing |
| `tests/test_nr_ss0_table.py` | 5G NR SearchSpace0 (TS 38.213 Table 13-11, PR #122) scanner allow-set vs. phone refuse-gate (`<= 7`), exact `Fraction` `M` factors (`1/2`, `1`, `2`), and fail-closed bounds checks |

## Repository Layout

```text
cell-interop-check/
├── .github/workflows/
│   └── interop-check.yml
├── profiles/
│   └── nomodem_cell_v0.1.json
├── schema/
│   └── cell_caps_v0.1.schema.json
├── tools/
│   └── diff_caps.py
├── tests/
│   ├── test_diff_caps.py
│   ├── test_link_recovery.py
│   ├── test_mib_smooth_retry.py
│   ├── test_nr_ss0_table.py
│   ├── test_plmn_hygiene.py
│   ├── test_profile_nomodem_cell.py
│   ├── test_retx_gate.py
│   ├── test_rlc_am_and_wraparound.py
│   └── test_search_shift_and_jitter.py
├── LICENSE
└── README.md
