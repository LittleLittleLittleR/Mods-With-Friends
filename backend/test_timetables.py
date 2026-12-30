"""Tests for POST /api/timetables, using made-up modules so no network is needed."""
import time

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
            return main.NusmodsModule(title=code, semesterData=[{"semester": 1, "timetable": modules[code]}])

        monkeypatch.setattr(main, "fetch_module", fake_fetch)
        response = TestClient(main.app).post("/api/timetables", json={"users": list(users), **users, **extra})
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


LECTURE_AND_TUTORIAL = [
    lesson("Lecture", "1", "Monday", "1000", "1200"),
    lesson("Tutorial", "1", "Tuesday", "1000", "1100"), lesson("Tutorial", "2", "Thursday", "1000", "1100"),
]


def going(result, module):
    """Like classes(), but only the ones this user attends."""
    lessons = next(m["lessons"] for m in result["timetable"] if m["moduleCode"] == module)
    return sorted((l["lessonType"], l["classNo"], l["day"]) for l in lessons if l["attending"])


def lecture(result, module):
    return next(l for m in result["timetable"] if m["moduleCode"] == module for l in m["lessons"] if l["lessonType"] == "Lecture")


@pytest.mark.parametrize("strict", [True, False])
def test_skipped_lectures_are_shown_but_do_not_limit_the_plan(plan, strict):
    # The lecture of M1 is on a day off, and the one of M2 clashes with the only tutorial that suits
    modules = {"M1": LECTURE_AND_TUTORIAL, "M2": [
        lesson("Packaged Lecture", "1", "Thursday", "1000", "1100"), lesson("Laboratory", "1", "Friday", "1000", "1200")]}
    user = {"modules": ["M1", "M2"], "days_without_class": [1, 2, 3], "strict_limits": strict}
    result = plan(modules, {"A": {**user, "skip_lectures": ["m1", "M2"]}})["A"]
    assert going(result, "M1") == [("Tutorial", "2", "Thursday")]
    assert going(result, "M2") == [("Laboratory", "1", "Friday")]
    assert classes(result, "M1") == [("Lecture", "1", "Monday"), ("Tutorial", "2", "Thursday")]
    assert ("Packaged Lecture", "1", "Thursday") in classes(result, "M2")
    assert result["notes"] == []
    assert result["nusmods_link"].endswith("M1=LEC:(0);TUT:(2)&M2=LAB:(1);PLEC:(0)")


def test_lectures_say_which_friends_go(plan):
    users = {"A": {"modules": ["M1"], "skip_lectures": ["M1"]}, "B": {"modules": ["M1"]}, "C": {"modules": ["M1"]}}
    results = plan({"M1": LECTURE_AND_TUTORIAL}, users, shared={"M1": [["A", "B", "C"]]})
    shown = {u: (l["attending"], l["sharedWith"], l["skippedBy"]) for u in users for l in [lecture(results[u], "M1")]}
    assert shown == {"A": (False, ["B", "C"], []), "B": (True, ["C"], ["A"]), "C": (True, ["B"], ["A"])}
    # All three still share the tutorial, and nobody is reported as apart
    assert len({tuple(t for t in going(r, "M1") if t[0] == "Tutorial") for r in results.values()}) == 1
    assert all(r["notes"] == [] for r in results.values())


def test_a_skipped_lecture_is_the_one_friends_go_to(plan):
    users = {"A": {"modules": ["M1"], "skip_lectures": ["M1"]}, "B": {"modules": ["M1"], "earliest_start": 900}}
    results = plan({"M1": MORNING_OR_EVENING}, users, shared={"M1": [["A", "B"]]})
    assert lecture(results["A"], "M1")["classNo"] == lecture(results["B"], "M1")["classNo"] == "2"
    # Alone, it is the one that suits the user best
    alone = {"modules": ["M1"], "skip_lectures": ["M1"], "strict_limits": False, "earliest_start": 900}
    assert lecture(plan({"M1": MORNING_OR_EVENING}, {"A": alone})["A"], "M1")["classNo"] == "2"


def test_a_module_that_does_not_fit_shows_no_skipped_lecture(plan):
    user = {"modules": ["M1"], "skip_lectures": ["M1"], "days_without_class": [2, 4]}
    result = plan({"M1": LECTURE_AND_TUTORIAL}, {"A": user})["A"]
    assert classes(result, "M1") == []
    assert "no Tutorial class fits" in result["notes"][0]


def wishes(*modules, **limits):
    return {"modules": list(modules), "strict_limits": False, **limits}


def test_preferences_are_met_when_possible(plan):
    user = wishes("M1", earliest_start=600)
    result = plan({"M1": MORNING_OR_EVENING}, {"A": user})["A"]
    assert classes(result, "M1") == [("Lecture", "2", "Monday")]
    assert result["notes"] == []


def test_a_preference_never_costs_a_module(plan):
    result = plan({"M1": TWICE_WEEKLY}, {"A": wishes("M1", days_without_class=[4])})["A"]
    assert len(classes(result, "M1")) == 2
    assert result["notes"] == ["M1 Lecture is on Thursday 10:00 to 12:00: no other class suits you better."]


def test_a_preference_never_splits_friends(plan):
    modules = {"M1": MORNING_OR_EVENING, "M2": MORNING_OR_EVENING[1:]}
    users = {"A": wishes("M1", earliest_start=600), "B": {"modules": ["M1", "M2"]}}
    results = plan(modules, users, shared={"M1": [["A", "B"]]})
    assert classes(results["A"], "M1") == classes(results["B"], "M1") == [("Lecture", "1", "Monday")]
    assert results["A"]["notes"] == ["M1 Lecture is on Monday 08:00 to 10:00: this keeps you with friends."]
    # As a rule it does
    strict = {**users, "A": {**users["A"], "strict_limits": True}}
    assert classes(plan(modules, strict, shared={"M1": [["A", "B"]]})["A"], "M1") == [("Lecture", "2", "Monday")]


def test_note_says_when_a_clash_costs_a_preference(plan):
    modules = {"M1": MORNING_OR_EVENING, "M2": MORNING_OR_EVENING[1:]}
    result = plan(modules, {"A": wishes("M1", "M2", earliest_start=600)})["A"]
    assert result["notes"] == [
        "M1 Lecture is on Monday 08:00 to 10:00: the better ones clash with your other classes."]


def test_note_says_when_lunch_may_cost_a_preference(plan):
    lectures = [lesson("Lecture", "1", "Monday", "0800", "1000"), lesson("Lecture", "2", "Monday", "1200", "1400")]
    result = plan({"M1": lectures}, {"A": wishes("M1", earliest_start=600, set_lunch=True)})["A"]
    assert result["notes"] == [
        "M1 Lecture is on Monday 08:00 to 10:00: the better ones clash with your other classes or lunch."]


def test_preferences_never_miss_more_than_ignoring_them(plan):
    modules = {
        "M0": [lesson("Lecture", "1", "Monday", "1600", "1800"), lesson("Lecture", "2", "Wednesday", "1000", "1200")],
        "M1": [lesson("Lecture", "1", "Wednesday", "1000", "1200"), lesson("Lecture", "2", "Monday", "1400", "1600"),
               lesson("Lecture", "2", "Wednesday", "0800", "1000")],
    }
    result = plan(modules, {"A": wishes("M0", "M1", earliest_start=600, days_without_class=[1])})["A"]
    assert classes(result, "M0") == [("Lecture", "1", "Monday")]
    assert classes(result, "M1") == [("Lecture", "1", "Wednesday")]


def test_clash_leaves_out_only_the_later_module(plan):
    monday = [lesson("Lecture", "1", "Monday", "1400", "1600")]
    modules = {"M1": monday, "M2": monday, "M3": [lesson("Lecture", "1", "Friday", "1400", "1600")]}
    result = plan(modules, {"A": {"modules": ["M1", "M2", "M3"]}})["A"]
    assert classes(result, "M1") and classes(result, "M3")
    assert classes(result, "M2") == []
    assert result["notes"] == ["M2 left out: no combination was found that avoids clashes with your other modules."]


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
    assert "with Set Lunch turned off" in result["notes"][0]


def test_optional_classes_go_when_their_module_is_left_out(plan):
    module = [lesson("Lecture", "1", "Monday", "1000", "1200"), lesson("Tutorial", "1", "Tuesday", "1000", "1100")]
    user = {"modules": ["M1"], "optional_classes": {"M1": ["Tutorial"]}, "days_without_class": [1]}
    assert classes(plan({"M1": module}, {"A": user})["A"], "M1") == []


@pytest.mark.parametrize("lunch", [
    {"lunch_hours": 0}, {"lunch_hours": 1.5}, {"lunch_hours": 3}, {"lunch_window": [720]}, {"lunch_window": [840, 720]},
])
def test_impossible_lunch_settings_are_rejected(lunch):
    response = TestClient(main.app).post("/api/timetables", json={"users": ["A"], "A": {"set_lunch": True, **lunch}})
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


def test_module_is_kept_by_separating_friends_whatever_the_order(plan):
    m1 = [lesson("Tutorial", "1", "Monday", "1500", "1600"), lesson("Tutorial", "2", "Tuesday", "1500", "1600")]
    modules = {"M1": m1, "M2": m1[:1]}
    for order in (["M1", "M2"], ["M2", "M1"]):
        users = {"A": {"modules": order}, "B": {"modules": ["M1"], "days_without_class": [2]}}
        results = plan(modules, users, shared={"M1": [["A", "B"]]})
        assert classes(results["A"], "M2") == [("Tutorial", "1", "Monday")]
        assert classes(results["A"], "M1") == [("Tutorial", "2", "Tuesday")]
        assert results["A"]["notes"] == ["M1: could not share every class with B."]


def test_friends_who_can_share_do_so_when_a_third_cannot(plan):
    days = ["Monday", "Tuesday", "Wednesday"]
    module = [lesson("Tutorial", str(n), day, "1500", "1600") for n, day in enumerate(days, start=1)]
    users = {"A": {"modules": ["M1"], "days_without_class": [3]}, "B": {"modules": ["M1"], "days_without_class": [1, 3]},
             "C": {"modules": ["M1"], "days_without_class": [1, 2]}}
    results = plan({"M1": module}, users, shared={"M1": [["A", "B", "C"]]})
    assert classes(results["A"], "M1") == classes(results["B"], "M1") == [("Tutorial", "2", "Tuesday")]
    assert classes(results["C"], "M1") == [("Tutorial", "3", "Wednesday")]


def test_module_codes_may_be_lowercase(plan):
    user = {"modules": [" m1 "], "compulsory_classes": {"m1": {"Lecture": "2"}}}
    assert classes(plan({"M1": MORNING_OR_EVENING}, {"A": user})["A"], "M1") == [("Lecture", "2", "Monday")]


def test_unknown_lesson_type_in_a_setting_gets_a_note(plan):
    user = {"modules": ["M1"], "compulsory_classes": {"M1": {"Tutorials": "2"}}}
    assert "names an unknown lesson type" in plan({"M1": MORNING_OR_EVENING}, {"A": user})["A"]["notes"][0]


def test_large_impossible_request_is_quick(plan):
    slots = [lesson("Tutorial", str(n), ["Monday", "Tuesday"][n % 2], "0900", "1100") for n in range(100)]
    names, codes = [f"U{n}" for n in range(10)], [f"M{n}" for n in range(10)]
    start = time.perf_counter()
    plan({code: slots for code in codes}, {name: {"modules": codes} for name in names}, shared={c: [names] for c in codes})
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("body", [
    {"users": None}, {"users": [{}]}, {"users": ["shared"], "shared": {}},
    {"users": ["A"], "A": {"modules": ["../../x"]}}, {"users": ["A"], "A": {"setlunch": True}},
])
def test_malformed_requests_are_rejected_clearly(body):
    assert TestClient(main.app).post("/api/timetables", json=body).status_code == 422


@pytest.mark.parametrize("content", [b"null", b"<html>"])
def test_unreadable_nusmods_reply(monkeypatch, content):
    async def odd_reply(self, url, **kwargs):
        return httpx.Response(200, content=content)

    monkeypatch.setattr(httpx.AsyncClient, "get", odd_reply)
    response = TestClient(main.app).post("/api/timetables", json={"users": ["A"], "A": {"modules": ["M1"]}})
    assert response.status_code == 502


def test_sharing_is_not_forced_when_not_requested(plan):
    modules = {"M1": MORNING_OR_EVENING, "M2": MORNING_OR_EVENING[:1], "M3": MORNING_OR_EVENING[1:]}
    results = plan(modules, {"A": {"modules": ["M1", "M2"]}, "B": {"modules": ["M1", "M3"]}})
    assert classes(results["A"], "M1") == [("Lecture", "2", "Monday")]
    assert classes(results["B"], "M1") == [("Lecture", "1", "Monday")]


def test_unreachable_nusmods_is_not_reported_as_a_missing_module(monkeypatch):
    async def fail(self, url, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail)
    response = TestClient(main.app).post("/api/timetables", json={"users": ["A"], "A": {"modules": ["M1"]}})
    assert response.status_code == 502


def test_lessons_say_which_friends_attend(plan):
    users = {"A": {"modules": ["M1"]}, "B": {"modules": ["M1"]}, "C": {"modules": ["M1"], "earliest_start": 720}}
    results = plan({"M1": MORNING_OR_EVENING}, users, shared={"M1": [["A", "B"]]})
    shared_with = {name: r["timetable"][0]["lessons"][0]["sharedWith"] for name, r in results.items()}
    assert shared_with == {"A": ["B"], "B": ["A"], "C": []}


def test_options_differ_but_keep_modules_and_sharing(monkeypatch):
    slots = [("Monday", "0800", "0900"), ("Tuesday", "1200", "1300"), ("Wednesday", "1700", "1800")]
    module = [lesson("Tutorial", str(n), *slot) for n, slot in enumerate(slots, start=1)]

    async def fake_fetch(client, code):
        return main.NusmodsModule(title=code, semesterData=[{"semester": 1, "timetable": module}])

    monkeypatch.setattr(main, "fetch_module", fake_fetch)
    body = {"users": ["A", "B"], "A": {"modules": ["M1", "M2"]}, "B": {"modules": ["M1"]}, "shared": {"M1": [["A", "B"]]}}
    options = TestClient(main.app).post("/api/timetables/options", json=body).json()
    assert 2 <= len(options) <= 4
    assert len({str([classes(user, "M1") for user in option] + [classes(option[0], "M2")]) for option in options}) == len(options)
    for a, b in options:
        assert classes(a, "M1") == classes(b, "M1") != classes(a, "M2") != []


def test_invalid_numbers_get_a_readable_error():
    response = TestClient(main.app).post(
        "/api/timetables", content='{"users": ["A"], "A": {"earliest_start": NaN}}', headers={"Content-Type": "application/json"})
    assert response.status_code == 422
