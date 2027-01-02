# Layer-0 5G NR SearchSpace0 (TS 38.213 Table 13-11) invariant check (stdlib only).
# Matches NoModem PR #122 contract:
#   - Scanner supports SS0 rows 0..9 and 11
#   - M = 1/2 for rows {1, 3, 5, 7}, M = 1 for rows {0, 2, 4, 6, 11}, M = 2 for rows {8, 9}
#   - Phone (`nr_camp_sib1`) refuses SS0 >= 8 (fail-closed)

from fractions import Fraction

SCANNER_ALLOWED_SS0 = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11}
PHONE_MAX_ALLOWED_SS0 = 7
M_HALF_ROWS = {1, 3, 5, 7}
M_TWO_ROWS = {8, 9}


def ss0_scanner_allowed(idx: int) -> bool:
    if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx <= 15):
        raise ValueError(f"SS0 index out of bounds (0..15): {idx!r}")
    return idx in SCANNER_ALLOWED_SS0


def ss0_phone_allowed(idx: int) -> bool:
    if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx <= 15):
        raise ValueError(f"SS0 index out of bounds (0..15): {idx!r}")
    return idx <= PHONE_MAX_ALLOWED_SS0


def m_factor(idx: int) -> Fraction:
    if not ss0_scanner_allowed(idx):
        raise ValueError(f"unsupported SS0 index: {idx}")
    if idx in M_TWO_ROWS:
        return Fraction(2, 1)
    if idx in M_HALF_ROWS:
        return Fraction(1, 2)
    return Fraction(1, 1)


def test_scanner_vs_phone_gate():
    for i in range(16):
        assert ss0_phone_allowed(i) == (i <= 7)
        if i in {8, 9, 11}:
            assert ss0_scanner_allowed(i) is True
            assert ss0_phone_allowed(i) is False
    assert ss0_scanner_allowed(10) is False
    assert ss0_scanner_allowed(12) is False


def test_m_factors_exact_table_13_11():
    for r in (8, 9):
        assert m_factor(r) == Fraction(2, 1)
    for r in (1, 3, 5, 7):
        assert m_factor(r) == Fraction(1, 2)
    for r in (0, 2, 4, 6, 11):
        assert m_factor(r) == Fraction(1, 1)
    # Rows 8 and 9 must differ from M=1 once SSB index > 0
    for ssb_idx in (1, 3):
        assert ssb_idx * m_factor(8) != ssb_idx * 1
        assert ssb_idx * m_factor(9) != ssb_idx * 1


def test_invalid_ss0_fails_closed():
    for bad in (-1, 16, True, "8"):
        try:
            ss0_scanner_allowed(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")


if __name__ == "__main__":
    test_scanner_vs_phone_gate()
    test_m_factors_exact_table_13_11()
    test_invalid_ss0_fails_closed()
    print("ALL 3 NR SS0 PR #122 INVARIANT CHECKS PASSED (M=1/2, 1, 2 exact)")
