import re

# Reserved test/private PLMNs allowed in synthetic CI fixtures (3GPP TS 23.003 / ITU)
TEST_PLMN_RE = re.compile(r"^(001-0[0-9]|001-001|999-[0-9]{2,3})$")

ALLOWED_BANDWIDTHS_MHZ = {10, 15, 20}
SUPPORTED_PORTS = {1, 2, 4}


def validate_test_fixture(fixture: dict) -> str:
    """
    Fail-closed validator for synthetic cell_scan test fixtures.
    Prevents real operator PLMNs (e.g. 260-02) from leaking into CI tests,
    and checks 1-port SIB1 bandwidth coverage (10, 15, 20 MHz).
    """
    plmn = fixture.get("plmn", "")
    if not TEST_PLMN_RE.match(plmn):
        return "REAL_PLMN_IN_TEST"

    bw = fixture.get("bandwidth_mhz")
    if bw not in ALLOWED_BANDWIDTHS_MHZ:
        return "UNSUPPORTED_BW"

    ports = fixture.get("tx_ports")
    if ports not in SUPPORTED_PORTS:
        return "UNSUPPORTED_PORTS"

    return "OK"


def test_rejects_real_plmn_in_fixture():
    bad = {"plmn": "260-02", "tac": 12345, "cell_id": 987654, "bandwidth_mhz": 20, "tx_ports": 1}
    assert validate_test_fixture(bad) == "REAL_PLMN_IN_TEST"


def test_accepts_test_plmn_across_1port_bandwidths():
    for bw in (10, 15, 20):
        good = {"plmn": "001-01", "tac": 1, "cell_id": 100 + bw, "bandwidth_mhz": bw, "tx_ports": 1}
        assert validate_test_fixture(good) == "OK"


def test_existing_multiport_fixtures_unchanged():
    for ports in (2, 4):
        fixture = {"plmn": "001-01", "tac": 1, "cell_id": 200 + ports, "bandwidth_mhz": 20, "tx_ports": ports}
        assert validate_test_fixture(fixture) == "OK"


if __name__ == "__main__":
    test_rejects_real_plmn_in_fixture()
    test_accepts_test_plmn_across_1port_bandwidths()
    test_existing_multiport_fixtures_unchanged()
    print("ALL 3 PLMN & 1-PORT HYGIENE CHECKS PASSED (260-02 rejected, 001-01 accepted)")
