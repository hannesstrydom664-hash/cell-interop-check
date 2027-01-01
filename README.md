# cell-interop-check

Host-side deterministic verification harnesses for constrained cellular/RF edge devices—zero radio or hardware board required.

## Included Checks

- `tests/test_retx_gate.py` — Combined invariant test covering fail-closed decoder bounds (#111) and bounded 16-slot RLC/HARQ retransmission fencing (#116):
  i. Oversized order (`MAX_ORDER_LEN + 1`) rejected (`TOO_LONG`) with zero queue mutation.
  ii. Queue saturation (17 distinct active `seq_id`s) admits 1–16 and rejects #17 (`QUEUE_FULL`) with zero eviction.
  iii. Fresh-TB superseding (`tb_gen` incremented) replaces matching `seq_id` in place and resets `attempt = 0`.
  iv. Stale retransmission (`tb_gen < slot.tb_gen`) fenced (`STALE_EPOCH`) without mutating the active slot.
  v. NACK single-send and ACK byte bound (`test_nack_single_send_and_ack_byte_bound`) — asserts no duplicate un-ACK re-send on a NACKed block and bounds total acknowledged bytes to unique payload bytes sent (NoModem PR #116 review).
- `tests/test_plmn_hygiene.py` — Fail-closed test-fixture hygiene & 1-port SIB1 bandwidth check: rejects real operator PLMNs (e.g. `260-02`), accepts reserved test PLMNs (`001-01` / `999-*`), and verifies 1-port coverage across `10`, `15`, and `20` MHz without altering 2- or 4-port fixtures.
- `tests/test_mib_smooth_retry.py` — Host-side contract check for `mib_decode_smooth_retries()` (NoModem PR #92): bounds-checks odd smoothing `span`, preserves `MIB_NORMAL` / `MIB_FSTD` order, and enforces single PBCH/pilot demodulation (`7` FFTs within the `16` FFT host test budget) across 4-, 2-, and 1-port retries.
- `tools/diff_caps.py` — Conservative Layer-0 capability manifest diff CLI (`--jsonl`, `--fail-on-hard`) with commit SHA pinning, schema version checks, and `FREQ_EPS` tolerance.
- `tests/test_diff_caps.py` — Unit tests for `diff_caps.diff_manifests()` (identical clean match, `AUTH_REPRESENTATION_DIFF`, `PLMN_UNSPECIFIED`).
- `schema/cell_caps_v0.1.schema.json` — JSON Schema (Draft 2020-12) defining the `cell_caps_v0.1` manifest contract.

## Running Locally

```bash
pytest -v tests/
python tools/diff_caps.py --fail-on-hard left.json right.json
```

## License

MIT
