import random
from collections import Counter

import pytest

from hotbarshuffle.config import Config, Settings, load_config, save_config
from hotbarshuffle.engine import Engine
from hotbarshuffle.gradient import CURVES, GradientPlan, apply_curve
from hotbarshuffle.randomizer import WeightedPicker
from tests.test_engine import FakeEnv

F7, F9 = 0x76, 0x78


def test_two_stops_go_from_pure_start_to_pure_end():
    plan = GradientPlan((2, 7), layers=12)
    table = plan.table()
    assert table[0] == {2: 1.0} and table[-1] == {7: 1.0}
    ends = [w.get(7, 0.0) for w in table]
    assert all(b > a for a, b in zip(ends, ends[1:]))  # end block rises every layer
    assert abs(table[5][2] - 6 / 11) < 1e-9 and abs(table[5][7] - 5 / 11) < 1e-9
    assert all(abs(sum(w.values()) - 1) < 1e-9 for w in table)


def test_middle_stop_is_pure_at_its_layer_and_only_neighbors_mix():
    plan = GradientPlan((0, 4, 8), layers=9)
    assert plan.weights(0) == {0: 1.0}
    assert plan.weights(4) == {4: 1.0}
    assert plan.weights(8) == {8: 1.0}
    assert set(plan.weights(2)) == {0, 4}
    assert set(plan.weights(6)) == {4, 8}


def test_blend_mixes_the_ends_and_keeps_order():
    plan = GradientPlan((1, 3), layers=10, blend=0.5)
    bottom, top = plan.weights(0), plan.weights(9)
    assert 0.6 < bottom[1] < 0.9 and bottom[3] > 0.1  # 75% / 25%
    assert top[3] == pytest.approx(bottom[1])
    assert list(bottom) == [1, 3]  # stop order, for stable previews


@pytest.mark.parametrize("curve", CURVES)
def test_curves_keep_the_ends_and_never_go_back(curve):
    values = [apply_curve(i / 20, curve) for i in range(21)]
    assert values[0] == 0 and values[-1] == 1
    assert all(b >= a for a, b in zip(values, values[1:]))


def test_curve_shapes():
    assert apply_curve(0.25, "slow_start") < 0.25 < apply_curve(0.25, "slow_end")
    assert apply_curve(0.5, "smooth") == pytest.approx(0.5)
    assert apply_curve(0.1, "smooth") < 0.1


def test_excluded_slots_and_edge_cases():
    plan = GradientPlan((0, 5), layers=6)
    assert plan.weights(2, exclude={5}) == {0: 1.0}
    assert plan.weights(0, exclude={0}) == {}
    assert GradientPlan((), layers=6).weights(3) == {}
    assert GradientPlan((4,), layers=6).weights(3) == {4: 1.0}
    assert plan.weights(-5) == plan.weights(0) and plan.weights(99) == plan.weights(5)
    assert GradientPlan((0, 0, 5), layers=6).weights(0) == {0: 1.0}  # duplicates ignored


def make_engine(**overrides):
    s = Settings(**overrides)
    env = FakeEnv()
    eng = Engine(s, env, WeightedPicker(random.Random(4)))
    eng.set_gradient(GradientPlan((0, 3), layers=5))
    eng.set_enabled(True)
    return eng, env


def click(eng, t):
    eng.handle("rdown", None, t)
    eng.tick(t + 0.06)
    eng.handle("rup", None, t + 0.08)
    eng.tick(t + 0.09)


def test_layer_keys_move_and_clamp_and_report():
    eng, env = make_engine()
    seen = []
    eng.on_layer = lambda layer, moved: seen.append((layer, moved))
    eng.handle("key", F7, 0.0)  # already at the bottom
    for _ in range(6):
        eng.handle("key", F9, 0.0)
    eng.handle("key", F7, 0.0)
    assert seen == [(0, False), (1, True), (2, True), (3, True), (4, True), (4, False), (4, False), (3, True)]
    assert eng.layer == 3


def test_layer_keys_need_the_game_window():
    eng, env = make_engine()
    env.focused = False
    eng.handle("key", F9, 0.0)
    assert eng.layer == 0
    eng.settings.require_game_focus = False
    eng.handle("key", F9, 0.0)
    assert eng.layer == 1


def test_picks_follow_the_layer_weights():
    eng, env = make_engine()
    eng.set_current(0)
    for i in range(50):
        click(eng, float(i))
    assert set(eng.counts) == {0}  # bottom layer: start block only
    eng.counts.clear()
    eng.set_layer(2)  # middle: 50/50
    for i in range(4000):
        click(eng, 100.0 + i)
    share = eng.counts[3] / sum(eng.counts.values())
    assert abs(share - 0.5) < 0.03
    eng.set_layer(4)
    eng.counts.clear()
    for i in range(50):
        click(eng, 9000.0 + i)
    assert set(eng.counts) == {3}


def test_avoid_repeats_does_not_flatten_a_gradient():
    eng, env = make_engine(avoid_repeats=True)
    eng.set_gradient(GradientPlan((0, 3), layers=11))
    eng.set_layer(1)  # 90% start, 10% end
    eng.set_current(0)
    for i in range(3000):
        click(eng, float(i))
    assert eng.counts[0] / sum(eng.counts.values()) > 0.85


def test_layer_change_picks_a_new_block_at_once():
    eng, env = make_engine()
    eng.set_current(0)
    eng.handle("key", F9, 0.0)
    for _ in range(3):
        eng.handle("key", F9, 0.0)  # to the top: only the end block
    eng.tick(0.001)
    assert eng.current == 3 and env.pressed[-1] == ord("4")


def test_holding_a_stop_with_zero_weight_still_counts_as_in_the_gradient():
    eng, env = make_engine()
    env.selected = 3  # holds the end block at the bottom layer
    click(eng, 0.0)
    assert eng.current == 0 and env.pressed == [ord("1")]
    env.selected = 6  # a tool: not a stop
    eng.counts.clear()
    click(eng, 1.0)
    assert not eng.counts


def test_mix_mode_is_unchanged_after_gradient_off():
    eng, env = make_engine()
    eng.set_gradient(None)
    eng.set_pool({5: 1})
    eng.set_current(5)
    click(eng, 0.0)
    assert eng.counts == Counter({5: 1})


def test_gradient_config_round_trip_and_bad_values(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    cfg.mode = "gradient"
    cfg.gradient.stops = [4, 1, 7]
    cfg.gradient.layers = 20
    cfg.gradient.curve = "smooth"
    cfg.gradient.blend = 30
    cfg.gradient.layer = 6
    save_config(cfg, path)
    cfg2 = load_config(path)
    assert cfg2.mode == "gradient" and cfg2.gradient == cfg.gradient
    assert cfg2.gradient.plan() == GradientPlan((4, 1, 7), 20, "smooth", 0.3)

    import json

    data = json.loads(path.read_text())
    data["gradient"] = {"stops": [1, 1, "x", 12, True, 3], "layers": 1, "curve": "wiggle", "blend": 400, "layer": 50}
    data["mode"] = "other"
    path.write_text(json.dumps(data))
    cfg3 = load_config(path)
    assert cfg3.mode == "mix"
    g = cfg3.gradient
    assert g.stops == [1, 3] and g.layers == 2 and g.curve == "linear" and g.blend == 100 and g.layer == 1
