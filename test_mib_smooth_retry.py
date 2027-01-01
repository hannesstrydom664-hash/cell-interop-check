MAX_FFT_BUDGET = 16
PBCH_DEMOD_FFTS = 7
AVAILABLE_PILOTS = 17

RETRY_TABLE = [
    (4, 17),
    (4, 5),
    (2, 5),
    (1, 5),
]


def is_valid_span(span: int, available_pilots: int = AVAILABLE_PILOTS) -> bool:
    """Bounds-checked odd triangular smoothing span."""
    return isinstance(span, int) and span >= 1 and (span % 2 == 1) and span <= available_pilots


def run_mib_decode_mock(succeed_on=None, retry_table=RETRY_TABLE):
    """
    Host-side contract mock for esp_sdr_mib_decode / mib_decode_smooth_retries().
    Returns (attempts, fft_count, matched_entry).
    """
    attempts = []
    fft_count = 0

    # 1. Existing happy-path attempts always run first
    for mode in ("MIB_NORMAL", "MIB_FSTD"):
        attempts.append(mode)
        if succeed_on == mode:
            return attempts, fft_count, mode

    # 2. Demodulate PBCH & pilot symbols once, then reuse cached grids across retries
    fft_count += PBCH_DEMOD_FFTS
    for ports, span in retry_table:
        if not is_valid_span(span):
            raise ValueError(f"Invalid smoothing span={span} for available_pilots={AVAILABLE_PILOTS}")
        label = f"MIB_SMOOTH_{ports}p_s{span}"
        attempts.append(label)
        if succeed_on == (ports, span):
            return attempts, fft_count, (ports, span)

    return attempts, fft_count, None


def test_span_bounds_checked():
    assert is_valid_span(17) is True
    assert is_valid_span(5) is True
    assert is_valid_span(1) is True
    for bad in (0, -3, 4, 18, 19):
        assert is_valid_span(bad) is False, f"expected span={bad} to be rejected"


def test_attempt_order_preserves_normal_and_fstd():
    attempts, fft_count, matched = run_mib_decode_mock(succeed_on=(1, 5))
    assert attempts[:2] == ["MIB_NORMAL", "MIB_FSTD"]
    assert attempts[2:] == [
        "MIB_SMOOTH_4p_s17",
        "MIB_SMOOTH_4p_s5",
        "MIB_SMOOTH_2p_s5",
        "MIB_SMOOTH_1p_s5",
    ]
    assert matched == (1, 5)
    assert fft_count == PBCH_DEMOD_FFTS


def test_fft_budget_and_grid_reuse_on_full_miss():
    attempts, fft_count, matched = run_mib_decode_mock(succeed_on=None)
    assert matched is None
    assert len(attempts) == 2 + len(RETRY_TABLE)
    assert fft_count == PBCH_DEMOD_FFTS
    assert fft_count <= MAX_FFT_BUDGET


if __name__ == "__main__":
    test_span_bounds_checked()
    test_attempt_order_preserves_normal_and_fstd()
    test_fft_budget_and_grid_reuse_on_full_miss()
    print(f"ALL 3 MIB SMOOTH RETRY CHECKS PASSED (ffts={PBCH_DEMOD_FFTS}/{MAX_FFT_BUDGET})")
