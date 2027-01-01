import json

NOMODEM_CELL_PROFILE = {
    "schema_version": "0.1",
    "id": "nomodem-esp32s3-cell-multi-rat",
    "repo": "jonathanmuller/NoModem",
    "role": "cell",
    "hardware": "ESP32-S3",
    "execution_mode": "onboard",
    "usb_iq_streaming": False,
    "rats": ["4G", "3G", "5G", "NB-IoT"],
    "bands": [1],
    "bw_mhz": [10],
    "max_ue": 1,
    "features": {
        "sms": True,
        "pc_internet": True,
        "calls": False,
        "emergency_calls": False,
    },
    "safety": {
        "tx_default": "off",
        "shielded_lab_only": True,
    },
}

SYNTHETIC_UE_PROFILE = {
    "schema_version": "0.1",
    "id": "synthetic-ue-band1-10mhz",
    "repo": "cell-interop-check/fixtures",
    "role": "ue",
    "execution_mode": "onboard",
    "usb_iq_streaming": False,
    "rats": ["4G"],
    "bands": [1],
    "bw_mhz": [10],
}

HOST_SDR_MISMATCH_PROFILE = {
    "schema_version": "0.1",
    "id": "synthetic-host-sdr-ue",
    "repo": "cell-interop-check/fixtures",
    "role": "ue",
    "execution_mode": "host-sdr",
    "usb_iq_streaming": True,
    "rats": ["4G"],
    "bands": [1],
    "bw_mhz": [10],
}


def check_pair(left: dict, right: dict):
    """Protocol-agnostic Layer-0 interop gate. Returns (ok, reason)."""
    if left["role"] == right["role"]:
        return False, "ROLE_NOT_PAIRED"
    if left.get("usb_iq_streaming") != right.get("usb_iq_streaming"):
        return False, "IQ_STREAMING_MISMATCH"
    if not set(left["rats"]).intersection(right["rats"]):
        return False, "NO_COMMON_RAT"
    if not set(left["bands"]).intersection(right["bands"]):
        return False, "NO_COMMON_BAND"
    if not set(left["bw_mhz"]).intersection(right["bw_mhz"]):
        return False, "NO_COMMON_BW"
    return True, "COMPATIBLE"


def test_nomodem_cell_profile_invariants():
    # 1. Valid safety gates (fail-closed defaults)
    assert NOMODEM_CELL_PROFILE["safety"]["tx_default"] == "off"
    assert NOMODEM_CELL_PROFILE["safety"]["shielded_lab_only"] is True
    assert NOMODEM_CELL_PROFILE["usb_iq_streaming"] is False

    # 2. Valid pairing: cell <-> compatible UE
    ok, reason = check_pair(NOMODEM_CELL_PROFILE, SYNTHETIC_UE_PROFILE)
    assert (ok, reason) == (True, "COMPATIBLE"), (ok, reason)

    # 3. Hard reject: cell <-> cell
    ok, reason = check_pair(NOMODEM_CELL_PROFILE, NOMODEM_CELL_PROFILE)
    assert (ok, reason) == (False, "ROLE_NOT_PAIRED"), (ok, reason)

    # 4. Hard reject: onboard cell <-> host-SDR profile
    ok, reason = check_pair(NOMODEM_CELL_PROFILE, HOST_SDR_MISMATCH_PROFILE)
    assert (ok, reason) == (False, "IQ_STREAMING_MISMATCH"), (ok, reason)


if __name__ == "__main__":
    test_nomodem_cell_profile_invariants()
    # Dump canonical JSON so you can inspect it directly in Console
    print("ALL 4 NOMODEM CELL PROFILE CHECKS PASSED")
    print(json.dumps(NOMODEM_CELL_PROFILE, indent=2))
