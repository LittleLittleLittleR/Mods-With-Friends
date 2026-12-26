"""Tests for POST /timetables, using made-up modules so no network is needed."""
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import main

WEEKS = list(range(1, 14))


def lesson(lesson_type, class_no, day, start, end, weeks=WEEKS):
    return {"lessonType": lesson_type, "classNo": class_no, "day": day,
            "startTime": start, "endTime": end, "weeks": weeks, "venue": "COM1"}


@pytest.fixture
def plan(monkeypatch):
    """Returns plan(modules, users, **extra), which gives {username: result}."""
    def run(modules, users, **extra):
        async def fake_fetch(client, code):
            if code not in modules:
                raise HTTPException(status_code=404)
            return {"moduleCode": code, "title": code,
                    "semesterData": [{"semester": 1, "timetable": modules[code]}]}

        monkeypatch.setattr(main, "fetch_module", fake_fetch)
        response = TestClient(main.app).post("/timetables", json={"users": list(users), **users, **extra})
        assert response.status_code == 200, response.text
        return {user["username"]: user for user in response.json()}
    return run


def classes(result, module):
    """The chosen (lessonType, classNo, day) entries for one module."""
    lessons = next(m["lessons"] for m in result["timetable"] if m["moduleCode"] == module)
    return sorted((l["lessonType"], l["classNo"], l["day"]) for l in lessons)


TWICE_WEEKLY = [lesson("Lecture", "1", "Monday", "1000", "1200"), lesson("Lecture", "1", "Thursday", "1000", "1200")]
MORNING_OR_EVENING = [lesson("Lecture", "1", "Monday", "0800", "1000"), lesson("Lecture", "2", "Monday", "1600", "1800")]


def test_all_weekly_sessions_are_returned(plan):
    result = plan({"M1": TWICE_WEEKLY}, {"A": {"modules": ["M1"]}})["A"]
    assert classes(result, "M1") == [("Lecture", "1", "Monday"), ("Lecture", "1", "Thursday")]
    assert result["nusmods_link"].endswith("/sem-1/share?M1=LEC:(0,1)")
    assert result["notes"] == []


def test_clash_with_second_session_is_noticed(plan):
    other = [lesson("Lecture", "1", "Thursday", "1000", "1200"), lesson("Lecture", "2", "Friday", "1000", "1200")]
    result = plan({"M1": TWICE_WEEKLY, "M2": other}, {"A": {"modules": ["M1", "M2"]}})["A"]
    assert classes(result, "M2") == [("Lecture", "2", "Friday")]


def test_lesson_types_may_reuse_a_class_number(plan):
    module = [lesson("Lecture", "1", "Monday", "1000", "1200"), lesson("Tutorial", "1", "Tuesday", "1400", "1500")]
    result = plan({"M1": module}, {"A": {"modules": ["M1"]}})["A"]
    assert classes(result, "M1") == [("Lecture", "1", "Monday"), ("Tutorial", "1", "Tuesday")]


def test_class_is_rejected_if_any_session_breaks_a_limit(plan):
    result = plan({"M1": TWICE_WEEKLY}, {"A": {"modules": ["M1"], "days_without_class": [4]}})["A"]
    assert classes(result, "M1") == []
    assert "no Lecture class fits" in result["notes"][0]


def test_clash_leaves_out_only_the_later_module(plan):
    monday = [lesson("Lecture", "1", "Monday", "1400", "1600")]
    modules = {"M1": monday, "M2": monday, "M3": [lesson("Lecture", "1", "Friday", "1400", "1600")]}
    result = plan(modules, {"A": {"modules": ["M1", "M2", "M3"]}})["A"]
    assert classes(result, "M1") and classes(result, "M3")
    assert classes(result, "M2") == []
    assert result["notes"] == ["M2 left out: no combination was found that avoids clashes and keeps shared classes together."]


def test_classes_in_different_weeks_do_not_clash(plan):
    modules = {"M1": [lesson("Laboratory", "1", "Monday", "1400", "1600", [1, 3, 5])],
               "M2": [lesson("Laboratory", "1", "Monday", "1400", "1600", [2, 4, 6])]}
    assert plan(modules, {"A": {"modules": ["M1", "M2"]}})["A"]["notes"] == []


def test_weeks_given_as_a_date_range(plan):
    dates = {"start": "2027-05-10", "end": "2027-06-18"}
    result = plan({"M1": [lesson("Tutorial", "1", "Monday", "1400", "1600", dates)]}, {"A": {"modules": ["M1"]}})["A"]
    assert classes(result, "M1") == [("Tutorial", "1", "Monday")]


OVER_LUNCH = [lesson("Lecture", "1", "Monday", "1200", "1400")]
HALF_OF_LUNCH = [lesson("Lecture", "2", "Monday", "1300", "1500")]


def test_set_lunch_on_avoids_classes_over_lunch(plan):
    result = plan({"M1": OVER_LUNCH + HALF_OF_LUNCH}, {"A": {"modules": ["M1"], "set_lunch": True}})["A"]
    assert classes(result, "M1") == [("Lecture", "2", "Monday")]


def test_set_lunch_off_lets_lessons_run_through_lunch(plan):
    result = plan({"M1": OVER_LUNCH}, {"A": {"modules": ["M1"], "set_lunch": False}})["A"]
    assert classes(result, "M1") == [("Lecture", "1", "Monday")]
    assert result["notes"] == []


def test_lunch_length_is_set_in_hours(plan):
    late = [lesson("Lecture", "3", "Monday", "1400", "1600")]
    user = {"modules": ["M1"], "set_lunch": True, "lunch_hours": 2}
    assert classes(plan({"M1": HALF_OF_LUNCH + late}, {"A": user})["A"], "M1") == [("Lecture", "3", "Monday")]


def test_note_says_when_set_lunch_is_why_a_module_is_missing(plan):
    result = plan({"M1": OVER_LUNCH}, {"A": {"modules": ["M1"], "set_lunch": True}})["A"]
    assert classes(result, "M1") == []
    assert "turn Set Lunch off" in result["notes"][0]


def test_optional_classes_go_when_their_module_is_left_out(plan):
    module = [lesson("Lecture", "1", "Monday", "1000", "1200"), lesson("Tutorial", "1", "Tuesday", "1000", "1100")]
    user = {"modules": ["M1"], "optional_classes": {"M1": ["Tutorial"]}, "days_without_class": [1]}
    assert classes(plan({"M1": module}, {"A": user})["A"], "M1") == []


@pytest.mark.parametrize("lunch", [
    {"lunch_hours": 0}, {"lunch_hours": 1.5}, {"lunch_hours": 3}, {"lunch_window": [720]}, {"lunch_window": [840, 720]},
])
def test_impossible_lunch_settings_are_rejected(lunch):
    response = TestClient(main.app).post("/timetables", json={"users": ["A"], "A": {"set_lunch": True, **lunch}})
    assert response.status_code == 422


def test_optional_class_gives_way_to_a_required_one(plan):
    monday = [lesson("Lecture", "1", "Monday", "1400", "1600")]
    user = {"modules": ["M1", "M2"], "optional_classes": {"M1": ["Lecture"]}}
    result = plan({"M1": monday, "M2": monday}, {"A": user})["A"]
    assert classes(result, "M1") == [] and classes(result, "M2")
    assert result["notes"][0].startswith("M1 Lecture (optional) left out")


def test_friends_share_a_class_both_can_attend(plan):
    users = {"A": {"modules": ["M1"]}, "B": {"modules": ["M1"], "earliest_start": 720}}
    results = plan({"M1": MORNING_OR_EVENING}, users, shared={"M1": [["A", "B"]]})
    assert classes(results["A"], "M1") == classes(results["B"], "M1") == [("Lecture", "2", "Monday")]


def test_friends_who_cannot_share_still_get_timetables(plan):
    users = {"A": {"modules": ["M1"], "latest_end": 720}, "B": {"modules": ["M1"], "earliest_start": 720}}
    results = plan({"M1": MORNING_OR_EVENING}, users, shared={"M1": [["A", "B"]]})
    assert classes(results["A"], "M1") and classes(results["B"], "M1")
    assert results["A"]["timetable"][0]["sharedConflict"] is True
    assert results["A"]["notes"] == ["M1: could not share every class with B."]


def test_sharing_is_not_forced_when_not_requested(plan):
    modules = {"M1": MORNING_OR_EVENING, "M2": MORNING_OR_EVENING[:1], "M3": MORNING_OR_EVENING[1:]}
    results = plan(modules, {"A": {"modules": ["M1", "M2"]}, "B": {"modules": ["M1", "M3"]}})
    assert classes(results["A"], "M1") == [("Lecture", "2", "Monday")]
    assert classes(results["B"], "M1") == [("Lecture", "1", "Monday")]


def test_unreachable_nusmods_is_not_reported_as_a_missing_module(monkeypatch):
    async def fail(self, url, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail)
    response = TestClient(main.app).post("/timetables", json={"users": ["A"], "A": {"modules": ["M1"]}})
    assert response.status_code == 502
