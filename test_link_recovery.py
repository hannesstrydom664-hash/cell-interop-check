 MAX_MISSED_FRAMES = 3
MAX_RECOVERY_ATTEMPTS = 3


class LinkStateMachine:
    """Protocol-agnostic Layer-0 link recovery & stale-epoch fence."""

    def __init__(self, max_missed=MAX_MISSED_FRAMES, max_retries=MAX_RECOVERY_ATTEMPTS):
        self.state = "CONNECTED"
        self.epoch = 1
        self.missed = 0
        self.retries = 0
        self.max_missed = max_missed
        self.max_retries = max_retries
        self.accepted_packets = 0
        self.dropped_stale = 0

    def on_missed_frame(self):
        if self.state != "CONNECTED":
            return self.state
        self.missed += 1
        if self.missed >= self.max_missed:
            self.state = "LINK_LOST"
        return self.state

    def on_packet(self, pkt_epoch: int):
        # Fail-closed: reject packets from prior epochs or while link is down/failed
        if self.state != "CONNECTED" or pkt_epoch != self.epoch:
            self.dropped_stale += 1
            return False
        self.missed = 0
        self.accepted_packets += 1
        return True

    def attempt_recover(self, success: bool):
        if self.state != "LINK_LOST":
            return self.state
        self.retries += 1
        if success:
            self.epoch += 1
            self.missed = 0
            self.retries = 0
            self.state = "CONNECTED"
        elif self.retries >= self.max_retries:
            self.state = "FAILED_CLOSED"
        return self.state


def test_link_loss_and_recovery_happy_path():
    sm = LinkStateMachine()
    assert sm.on_packet(1) is True
    for _ in range(MAX_MISSED_FRAMES):
        sm.on_missed_frame()
    assert sm.state == "LINK_LOST"
    assert sm.on_packet(1) is False  # stale packet dropped during outage

    assert sm.attempt_recover(success=True) == "CONNECTED"
    assert sm.epoch == 2
    assert sm.on_packet(1) is False  # old epoch fenced after recovery
    assert sm.on_packet(2) is True   # new epoch accepted
    assert sm.dropped_stale == 2


def test_recovery_fails_closed_after_max_retries():
    sm = LinkStateMachine()
    for _ in range(MAX_MISSED_FRAMES):
        sm.on_missed_frame()
    assert sm.state == "LINK_LOST"
    assert sm.attempt_recover(False) == "LINK_LOST"
    assert sm.attempt_recover(False) == "LINK_LOST"
    assert sm.attempt_recover(False) == "FAILED_CLOSED"
    assert sm.on_packet(1) is False


if __name__ == "__main__":
    test_link_loss_and_recovery_happy_path()
    test_recovery_fails_closed_after_max_retries()
    print("ALL 2 LINK RECOVERY CHECKS PASSED (epoch fenced, fail-closed after 3 retries)")
