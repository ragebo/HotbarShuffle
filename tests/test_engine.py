import random
from collections import Counter

from hotbarshuffle.config import Settings
from hotbarshuffle.engine import Engine
from hotbarshuffle.randomizer import WeightedPicker, shares


class FakeEnv:
    def __init__(self):
        self.focused = True
        self.ready_state = (True, "")
        self.selected = None  # what the screen reader "sees"
        self.pressed = []

    def game_focused(self):
        return self.focused

    def ready(self):
        return self.ready_state

    def read_selected(self):
        return self.selected

    def press(self, vk, hold_ms):
        self.pressed.append(vk)
        self.selected = None  # the reader has not looked yet
        return True


def make(**overrides):
    s = Settings(**overrides)
    env = FakeEnv()
    eng = Engine(s, env, WeightedPicker(random.Random(1)))
    eng.set_pool({0: 1, 2: 1, 4: 1})
    eng.set_enabled(True)
    return eng, env


def click(eng, t, hold=0.08):
    eng.handle("rdown", None, t)
    eng.tick(t + 0.06)
    eng.handle("rup", None, t + hold)
    eng.tick(t + hold + 0.01)


def test_click_switches_after_delay_and_only_within_pool():
    eng, env = make(switch_delay_ms=45)
    eng.set_current(0)
    eng.handle("rdown", None, 0.0)
    assert eng.tick(0.01) is not None and not eng.counts  # not due yet
    eng.tick(0.05)
    assert sum(eng.counts.values()) == 1
    for i in range(200):
        click(eng, 1.0 + i)
    assert set(eng.counts) <= {0, 2, 4}
    assert all(vk in (ord("1"), ord("3"), ord("5")) for vk in env.pressed)


def test_no_switch_when_holding_a_slot_outside_the_pool():
    eng, env = make()
    env.selected = 7  # player holds slot 8, maybe a tool
    click(eng, 0.0)
    assert env.pressed == [] and not eng.counts


def test_disabled_and_not_ready_do_nothing():
    eng, env = make()
    eng.set_enabled(False)
    click(eng, 0.0)
    eng.set_enabled(True)
    env.ready_state = (False, "menu open")
    click(eng, 1.0)
    assert env.pressed == []


def test_repeat_while_held_and_stop_on_release():
    eng, env = make(repeat_interval_ms=200, avoid_repeats=True)
    eng.set_current(0)
    eng.handle("rdown", None, 0.0)
    t = 0.0
    while t < 1.0:
        t += 0.01
        eng.tick(t)
    held = sum(eng.counts.values())
    assert held == 5  # at 0.045, 0.245, 0.445, 0.645, 0.845
    eng.handle("rup", None, 1.0)
    for k in range(100):
        eng.tick(1.0 + k * 0.05)
    assert sum(eng.counts.values()) == held


def test_toggle_hotkey_and_slot_tracking():
    eng, env = make(toggle_hotkey="F8")
    seen = []
    eng.on_enabled = seen.append
    eng.handle("key", 0x77, 0.0)  # F8
    assert eng.enabled is False and seen == [False]
    eng.handle("key", ord("6"), 0.0)
    assert eng.current == 5
    eng.handle("scroll", -1, 0.0)  # wheel down
    assert eng.current == 6
    eng.handle("scroll", 1, 0.0)
    eng.handle("scroll", 1, 0.0)
    assert eng.current == 4


def test_release_trigger():
    eng, env = make(trigger="release")
    eng.set_current(0)
    eng.handle("rdown", None, 0.0)
    eng.tick(0.2)
    assert not eng.counts
    eng.handle("rup", None, 0.3)
    eng.tick(0.32)
    assert sum(eng.counts.values()) == 1


def test_empty_slots_are_skipped():
    eng, env = make()
    eng.set_current(0)
    eng.set_empty({2, 4})
    for i in range(50):
        click(eng, float(i))
    assert set(eng.counts) == {0}


def test_weights_give_expected_mix():
    eng, env = make(avoid_repeats=False)
    eng.set_pool({0: 60, 1: 30, 2: 10})
    eng.set_current(0)
    for i in range(6000):
        click(eng, float(i))
    total = sum(eng.counts.values())
    got = {k: v / total for k, v in eng.counts.items()}
    for slot, want in shares({0: 60, 1: 30, 2: 10}).items():
        assert abs(got[slot] - want) < 0.025, (slot, got[slot], want)


def test_avoid_repeat_shares_match_simulation():
    weights = {0: 50, 1: 30, 2: 20}
    picker = WeightedPicker(random.Random(3))
    cur = 0
    counts = Counter()
    for _ in range(40000):
        cur = picker.pick(weights, cur, avoid_repeat=True)
        counts[cur] += 1
    expected = shares(weights, avoid_repeat=True)
    for slot in weights:
        assert abs(counts[slot] / 40000 - expected[slot]) < 0.01
    assert shares({}, True) == {}
    assert shares({3: 5}, True) == {3: 1.0}
