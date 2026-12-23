from safewatch import rules

BIKE = (100, 200, 200, 400)
RIDER = (105, 60, 195, 330)


def test_rider_on_bike():
    assert rules.is_riding(RIDER, BIKE)


def test_rider_seen_from_a_high_camera():
    # the person box ends where the bike box begins
    assert rules.is_riding((95, 40, 210, 198), BIKE)


def test_person_walking_beside_a_bike():
    assert not rules.is_riding((230, 150, 290, 400), BIKE)


def test_person_standing_in_front_of_a_bike():
    assert not rules.is_riding((110, 180, 190, 520), BIKE)


def test_two_bikes_side_by_side_are_not_triple_riding():
    bikes = {1: (100, 200, 200, 400), 2: (210, 200, 310, 400)}
    people = {11: (105, 60, 190, 330), 12: (110, 80, 195, 340), 13: (215, 60, 305, 330)}
    assert rules.match_riders(people, bikes) == {1: [11, 12], 2: [13]}


def test_same_answer_at_every_resolution():
    for scale in (0.5, 1, 3):
        assert rules.is_riding([v * scale for v in RIDER], [v * scale for v in BIKE])


def test_head_of_a_passer_by_is_ignored():
    rider_head = {"box": (130, 65, 170, 110)}
    other_head = {"box": (400, 65, 440, 110)}
    assert rules.heads_of_riders([rider_head, other_head], [RIDER]) == [rider_head]


def test_phone_goes_to_the_person_holding_it():
    people = {1: (0, 0, 100, 200), 2: (300, 0, 400, 200)}
    assert rules.phone_holders(people, [(340, 90, 355, 110)]) == {2}
    assert rules.phone_holders(people, [(200, 90, 215, 110)]) == set()


def test_alert_needs_several_frames_and_comes_once():
    confirm = rules.Confirm(need=3, window=5)
    assert [confirm.update("a", hit) for hit in (1, 0, 1, 1, 1, 1)] == [False, False, False, True, False, False]


def test_one_bad_frame_gives_no_alert():
    confirm = rules.Confirm(need=3, window=5)
    assert not any(confirm.update("a", hit) for hit in (0, 1, 0, 0, 0, 1, 0))


def test_vehicle_is_counted_once_with_its_usual_label():
    count = rules.UniqueCount(min_frames=3)
    for label in ("car", "truck", "car", "car"):
        count.update(7, label)
    count.update(8, "car")  # seen in one frame only
    assert count.totals() == {"car": 1}


def test_line_count_ignores_shaking_on_the_line():
    line = rules.LineCount(y=100, margin=5)
    for middle in (60, 97, 102, 99, 140):
        line.update(1, "car", (0, middle - 10, 20, middle + 10))
    assert (line.down["car"], line.up["car"]) == (1, 0)
