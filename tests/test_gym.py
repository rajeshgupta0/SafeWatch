import math

import pytest

from safewatch import gym


def person(knee=175, back=0):
    """A side view of someone standing, with the given knee angle and lean of the back."""
    points = [[0, 0] for _ in range(17)]
    ankle, knee_at = (100, 400), (100, 300)
    turn = math.radians(180 - knee)
    hip = (knee_at[0] - 100 * math.sin(turn), knee_at[1] - 100 * math.cos(turn))
    lean = math.radians(back)
    shoulder = (hip[0] + 120 * math.sin(lean), hip[1] - 120 * math.cos(lean))
    for i, spot in ((5, shoulder), (7, shoulder), (9, shoulder), (11, hip), (13, knee_at), (15, ankle)):
        points[i] = points[i + 1] = list(spot)
    return points, [1.0] * 17


def do(coach, knees, back=0, start=0.0):
    said = []
    for n, knee in enumerate(knees):
        said += coach.update(*person(knee, back), start + n * 0.1)
    return said


DOWN_AND_UP = [175] * 6 + [140, 110, 90] + [80] * 6 + [100, 130, 160] + [175] * 6
HALF_WAY = [175] * 6 + [140, 125] + [120] * 6 + [140, 160] + [175] * 6


def test_angle():
    assert gym.angle((0, 1), (0, 0), (1, 0)) == pytest.approx(90)
    assert gym.angle((-1, 0), (0, 0), (1, 0)) == pytest.approx(180)


def test_full_squats_are_counted():
    coach = gym.Coach("squat")
    assert do(coach, DOWN_AND_UP * 3) == []
    assert (coach.reps, coach.good) == (3, 3)


def test_half_squat_is_not_counted():
    coach = gym.Coach("squat")
    assert do(coach, HALF_WAY) == ["Go lower"]
    assert coach.reps == 0


def test_bent_back_is_told_once_and_spoils_the_rep():
    coach = gym.Coach("squat")
    assert do(coach, DOWN_AND_UP, back=65) == ["Keep your chest up"]
    assert (coach.reps, coach.good) == (1, 0)


def test_hidden_legs_give_no_reps():
    coach = gym.Coach("squat")
    points, conf = person(80)
    conf[13] = conf[14] = 0.1
    assert coach.update(points, conf, 0) == []
    assert "whole body" in coach.message


def test_plank_time_stops_when_standing():
    coach = gym.Coach("plank")
    do(coach, [175] * 20)
    assert coach.held == 0
