SAMPLE_RATE_HZ = 16_000_000
NYQUIST_HZ = SAMPLE_RATE_HZ // 2  # 8 MHz
MAX_JITTER_MS = 5
DEFAULT_JITTER_MS = 5


def compute_search_shift(target_mhz: float, sample_rate_hz: int = SAMPLE_RATE_HZ):
    """
    Tune to nearest whole MHz and compute the host-side frequency shift (Hz).
    Returns (tune_mhz, shift_hz).
    """
    tune_mhz = round(target_mhz)
    shift_hz = round((target_mhz - tune_mhz) * 1_000_000)
    if abs(shift_hz) >= (sample_rate_hz // 2):
        raise ValueError(f"shift_hz={shift_hz} exceeds Nyquist bound")
    return tune_mhz, shift_hz


def validate_jitter_ms(jitter_ms: int) -> bool:
    """Bounds check for --jitter-ms (0 disables jitter; max is 5 ms sync period)."""
    return isinstance(jitter_ms, int) and not isinstance(jitter_ms, bool) and 0 <= jitter_ms <= MAX_JITTER_MS


def test_search_shift_fractional_mhz():
    tune_mhz, shift_hz = compute_search_shift(2120.3)
    assert tune_mhz == 2120
    assert shift_hz == 300_000
    assert abs(shift_hz) < NYQUIST_HZ


def test_search_shift_whole_mhz_and_negative_offset():
    assert compute_search_shift(2120.0) == (2120, 0)
    assert compute_search_shift(2119.7) == (2120, -300_000)


def test_jitter_ms_bounds():
    assert validate_jitter_ms(0) is True
    assert validate_jitter_ms(DEFAULT_JITTER_MS) is True
    assert validate_jitter_ms(3) is True
    for bad in (-1, 6, 10, True, 2.5):
        assert validate_jitter_ms(bad) is False, f"expected jitter_ms={bad!r} to be rejected"


if __name__ == "__main__":
    test_search_shift_fractional_mhz()
    test_search_shift_whole_mhz_and_negative_offset()
    test_jitter_ms_bounds()
    print("ALL 3 SEARCH_SHIFT & JITTER CHECKS PASSED (2120.3 -> 2120 MHz +300 kHz, jitter 0..5 ms)")
