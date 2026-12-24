import random

import pytest

from core.cube import Cube, parse_turn
from core.scramble import ScrambleGuide, make_scramble

OPPOSITE = {"U": "D", "D": "U", "R": "L", "L": "R", "F": "B", "B": "F"}


def quarter_turns(notation):
    """真方塊只會回報 90 度的轉動。"""
    return [notation[0]] * 2 if notation.endswith("2") else [notation]


def after(notations):
    cube = Cube()
    for notation in notations:
        cube.turn(parse_turn(notation))
    return cube.facelets()


def test_scramble_rules():
    scrambles = [make_scramble(random.Random(seed)) for seed in range(300)]
    assert len(set(scrambles)) == 300
    for steps in scrambles:
        assert len(steps) == 20
        faces = [step[0] for step in steps]
        for a, b in zip(faces, faces[1:]):
            assert a != b
        for a, b, c in zip(faces, faces[1:], faces[2:]):
            assert not (a == c and OPPOSITE[a] == b)


def test_following_the_steps_finishes_the_scramble():
    guide = ScrambleGuide(("R", "U2", "F'"))
    assert (guide.next_turn, guide.is_correction, guide.done) == ("R", False, (False, False, False))
    guide.turn("R")
    guide.turn("U'")                                # 180 度往哪邊轉都可以
    assert (guide.next_turn, guide.done) == ("U'", (True, False, False))
    guide.turn("U'")
    guide.turn("F'")
    assert guide.is_finished and guide.next_turn is None and all(guide.done)


def test_wrong_direction_becomes_a_half_turn():
    guide = ScrambleGuide(("R", "U"))
    guide.turn("R'")
    assert (guide.next_turn, guide.is_correction) == ("R2", False)


def test_wrong_face_shows_how_to_undo_it():
    guide = ScrambleGuide(("R", "U"))
    guide.turn("F")
    assert (guide.next_turn, guide.is_correction) == ("F'", True)
    guide.turn("D")
    assert guide.next_turn == "D'"
    guide.turn("D'")
    guide.turn("F'")
    assert (guide.next_turn, guide.is_correction) == ("R", False)


def test_opposite_faces_can_be_done_in_any_order():
    guide = ScrambleGuide(("R", "L", "U"))
    guide.turn("L")
    assert (guide.next_turn, guide.is_correction, guide.done) == ("R", False, (False, True, False))
    guide.turn("R")
    assert guide.next_turn == "U"


@pytest.mark.parametrize("seed", range(40))
def test_random_mistakes_can_always_be_repaired(seed):
    rng = random.Random(seed)
    steps = make_scramble(rng)
    guide, turned = ScrambleGuide(steps), []
    while not guide.is_finished:
        wrong = rng.random() < 0.3 and len(turned) < 150
        advice = rng.choice("UDLRFB") + rng.choice(["", "'"]) if wrong else guide.next_turn
        for turn in quarter_turns(advice):
            guide.turn(turn)
            turned.append(turn)
    assert after(turned) == after(steps)
