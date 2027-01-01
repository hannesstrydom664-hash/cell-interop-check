SAMPLE_RATE_HZ = 16_000_000
NYQUIST_HZ = SAMPLE_RATE_HZ // 2  # 8 MHz


def compute_search_shift(
    target_mhz: float,
    tune_offset_mhz: float = 0.0,
    sample_rate_hz: int = SAMPLE_RATE_HZ,
):
    """
    Match receive.py: tune_mhz = round(freq) + --tune-offset-mhz.
    Returns (tune_mhz, shift_hz).
    """
    tune_mhz = round(target_mhz) + tune_offset_mhz
    shift_hz = round((target_mhz - tune_mhz) * 1_000_000)
    if abs(shift_hz) >= (sample_rate_hz // 2):
        raise ValueError(f"shift_hz={shift_hz} exceeds Nyquist bound")
    return tune_mhz, shift_hz


def validate_jitter_ms(jitter_ms) -> bool:
    """--jitter-ms accepts non-negative ints or floats (no upper limit; 2.5 and >5 are valid)."""
    return (
        isinstance(jitter_ms, (int, float))
        and not isinstance(jitter_ms, bool)
        and jitter_ms >= 0
    )


def test_search_shift_fractional_mhz():
    tune_mhz, shift_hz = compute_search_shift(2120.3)
    assert tune_mhz == 2120
    assert shift_hz == 300_000
    assert abs(shift_hz) < NYQUIST_HZ


def test_search_shift_with_tune_offset():
    tune_mhz, shift_hz = compute_search_shift(2120.3, tune_offset_mhz=-2)
    assert tune_mhz == 2118
    assert shift_hz == 2_300_000
    assert abs(shift_hz) < NYQUIST_HZ


def test_search_shift_whole_mhz_and_negative_offset():
    assert compute_search_shift(2120.0) == (2120, 0)
    assert compute_search_shift(2119.7) == (2120, -300_000)


def test_jitter_ms_bounds():
    for good in (0, 2.5, 5, 10):
        assert validate_jitter_ms(good) is True, f"expected jitter_ms={good!r} to be accepted"
    for bad in (-1, -0.5, True, False):
        assert validate_jitter_ms(bad) is False, f"expected jitter_ms={bad!r} to be rejected"


if __name__ == "__main__":
    test_search_shift_fractional_mhz()
    test_search_shift_with_tune_offset()
    test_search_shift_whole_mhz_and_negative_offset()
    test_jitter_ms_bounds()
    print("ALL 4 SEARCH_SHIFT & JITTER CHECKS PASSED (decimals, >5 ms, --tune-offset-mhz)")
