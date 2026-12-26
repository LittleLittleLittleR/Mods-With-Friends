"""
Chooses classes for a group of friends. Pure logic: no web or network code.

How it works: modules are added one at a time, in the order they were requested.
Each time, a backtracking search looks for a set of classes where nobody has a
clash. If a new module cannot fit, only that module is left out and a note says why.
"""
from dataclasses import dataclass

from pydantic import BaseModel, Field, model_validator

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Maps NUSMods day strings to weekday numbers (Monday = 1)
DAY_MAP = {day: number for number, day in enumerate(DAYS, start=1)}

# Give up on a search after this many steps, so an impossible request still returns quickly
MAX_SEARCH_STEPS = 3000


class UserConfig(BaseModel):
    modules: list[str] = []
    earliest_start: int | None = None        # minutes from midnight, e.g. 10*60 = 600
    latest_end: int | None = None            # minutes from midnight, e.g. 18*60 = 1080
    set_lunch: bool = False                  # "Set Lunch": on keeps lunch free, off lets lessons run through it
    lunch_hours: int = Field(default=1, ge=1)     # length of lunch, in blocks of 1 hour
    lunch_window: list[int] = [12 * 60, 14 * 60]  # lunch falls within [start_min, end_min]
    days_without_lunch: list[int] = []       # weekday numbers (1=Mon … 5=Fri)
    days_without_class: list[int] = []       # weekday numbers with no classes allowed
    optional_classes: dict[str, list[str]] = {}        # module -> [lessonTypes]
    compulsory_classes: dict[str, dict[str, str]] = {} # module -> {lessonType -> classNo}

    @model_validator(mode="after")
    def check_lunch(self):
        if len(self.lunch_window) != 2 or self.lunch_window[1] - self.lunch_window[0] < self.lunch_hours * 60:
            raise ValueError("lunch_window must be [start, end] and long enough for lunch_hours")
        return self

    def all_modules(self) -> list[str]:
        """Listed modules, then any that only appear in compulsory_classes."""
        return list(dict.fromkeys([*self.modules, *self.compulsory_classes]))


@dataclass(eq=False)
class ClassOption:
    """One class a student can sign up for, with ALL of its weekly sessions."""
    class_no: str
    sessions: list[dict]


@dataclass(eq=False)
class Choice:
    """One decision: which class of this lesson type these users attend together."""
    module: str
    lesson_type: str
    users: list[str]
    options: list[ClassOption]


# Each user's result: module -> lessonType -> chosen class
Timetable = dict[str, dict[str, ClassOption]]


# ---------- time checks ----------

def time_str_to_minutes(time_str: str) -> int:
    """Convert a HHMM string (e.g. '0830') to minutes from midnight."""
    return int(time_str[:2]) * 60 + int(time_str[2:])


def sessions_clash(a: dict, b: dict) -> bool:
    if a["day"] != b["day"] or a["endTime"] <= b["startTime"] or b["endTime"] <= a["startTime"]:
        return False
    # NUSMods gives some weeks as a date range instead of a list; assume those overlap
    if isinstance(a["weeks"], list) and isinstance(b["weeks"], list):
        return bool(set(a["weeks"]) & set(b["weeks"]))
    return True


def options_clash(a: ClassOption, b: ClassOption) -> bool:
    return any(sessions_clash(x, y) for x in a.sessions for y in b.sessions)


def has_lunch(sessions: list[dict], day: int, config: UserConfig) -> bool:
    """True if the lunch window on this day still has a long enough free gap."""
    if not config.set_lunch or day in config.days_without_lunch:
        return True
    free_from, window_end = config.lunch_window
    needed = config.lunch_hours * 60
    busy = sorted(
        (time_str_to_minutes(s["startTime"]), time_str_to_minutes(s["endTime"]))
        for s in sessions if DAY_MAP[s["day"]] == day
    )
    if not busy:
        return True
    for start, end in busy:
        if min(start, window_end) - free_from >= needed:
            return True
        free_from = max(free_from, end)
    return window_end - free_from >= needed


# ---------- building the choices ----------

def is_allowed(option: ClassOption, lesson_type: str, module: str, config: UserConfig) -> bool:
    """Check one class against a user's limits. Every session has to satisfy them."""
    pinned = config.compulsory_classes.get(module, {}).get(lesson_type)
    if pinned is not None and option.class_no != pinned:
        return False
    for session in option.sessions:
        if DAY_MAP[session["day"]] in config.days_without_class:
            return False
        if config.earliest_start is not None and time_str_to_minutes(session["startTime"]) < config.earliest_start:
            return False
        if config.latest_end is not None and time_str_to_minutes(session["endTime"]) > config.latest_end:
            return False
    return True


def group_classes(lessons: list[dict]) -> dict[str, list[ClassOption]]:
    """Group raw NUSMods lessons into classes: lessonType -> classes of that type."""
    classes: dict[str, dict[str, ClassOption]] = {}
    for lesson in lessons:
        by_number = classes.setdefault(lesson["lessonType"], {})
        by_number.setdefault(lesson["classNo"], ClassOption(lesson["classNo"], [])).sessions.append(lesson)
    return {lesson_type: list(by_number.values()) for lesson_type, by_number in classes.items()}


def build_choices(
    module: str,
    users: list[str],
    classes: dict[str, list[ClassOption]],
    configs: dict[str, UserConfig],
    optional: bool,
) -> list[Choice]:
    """One choice per lesson type, for the users to whom it is optional (or required)."""
    choices = []
    for lesson_type, options in classes.items():
        attending = [
            u for u in users
            if (lesson_type in configs[u].optional_classes.get(module, [])) == optional
        ]
        if attending:
            allowed = [o for o in options if all(is_allowed(o, lesson_type, module, configs[u]) for u in attending)]
            choices.append(Choice(module, lesson_type, attending, allowed))
    return choices


def friend_groups(users: list[str], shared: list[list[str]]) -> list[list[str]]:
    """Split a module's users into groups that must attend together. Overlapping groups merge."""
    groups = [[u] for u in users]
    for wanted in shared:
        together = [g for g in groups if set(g) & set(wanted)]
        if len(together) > 1:
            groups = [g for g in groups if g not in together] + [sum(together, [])]
    return groups


# ---------- search ----------

def solve(
    choices: list[Choice],
    configs: dict[str, UserConfig],
    ignore_lunch: bool = False,
) -> dict[Choice, ClassOption] | None:
    """
    Backtracking search for one class per choice, with no clashes and with lunch kept
    free for users who set it. Returns None if no such combination is found.
    """
    picked: dict[Choice, ClassOption] = {}
    steps = 0

    def keeps_lunch(choice: Choice, option: ClassOption) -> bool:
        if ignore_lunch:
            return True
        for user in choice.users:
            sessions = [s for c, o in picked.items() if user in c.users for s in o.sessions] + option.sessions
            for day in {DAY_MAP[s["day"]] for s in option.sessions}:
                if not has_lunch(sessions, day, configs[user]):
                    return False
        return True

    def search(remaining: dict[Choice, list[ClassOption]]) -> bool:
        nonlocal steps
        if not remaining:
            return True
        # Decide the choice with the fewest options left first: dead ends show up sooner
        choice = min(remaining, key=lambda c: len(remaining[c]))
        # Prefer classes that a friend already has, even if sharing was not requested
        friends = {
            o.class_no for c, o in picked.items()
            if (c.module, c.lesson_type) == (choice.module, choice.lesson_type)
        }
        for option in sorted(remaining[choice], key=lambda o: o.class_no not in friends):
            steps += 1
            if steps > MAX_SEARCH_STEPS:
                return False
            if not keeps_lunch(choice, option):
                continue
            # Remove every option that would now clash for somebody
            narrowed = {
                c: [o for o in options if not options_clash(o, option)] if set(c.users) & set(choice.users) else options
                for c, options in remaining.items() if c is not choice
            }
            if all(narrowed.values()):
                picked[choice] = option
                if search(narrowed):
                    return True
                del picked[choice]
        return False

    return picked if search({c: c.options for c in choices}) else None


# ---------- planning ----------

def plan_timetables(
    configs: dict[str, UserConfig],
    lessons_by_module: dict[str, list[dict]],
    shared: dict[str, list[list[str]]],
) -> tuple[dict[str, Timetable], dict[str, list[str]], set[tuple[str, str]]]:
    """
    Return each user's timetable, notes on anything that could not be met, and the
    (user, module) pairs where friends who asked to share ended up apart.
    """
    conflicts: set[tuple[str, str]] = set()
    notes: dict[str, list[str]] = {u: [] for u in configs}
    placed: list[Choice] = []
    picked: dict[Choice, ClassOption] = {}
    left_out: set[tuple[str, str]] = set()  # (user, module) pairs that did not fit

    def try_add(new: list[Choice]) -> bool:
        """Add choices to the plan if everything still fits. Earlier picks may move."""
        nonlocal placed, picked
        result = solve(placed + new, configs)
        if result is None:
            return False
        placed, picked = placed + new, result
        return True

    module_users: dict[str, list[str]] = {}
    for user, config in configs.items():
        for module in config.all_modules():
            module_users.setdefault(module, []).append(user)

    # Required classes go first, so that optional ones can never push them out
    for optional in (False, True):
        for module, users in module_users.items():
            classes = group_classes(lessons_by_module[module])
            if not classes:
                if not optional:
                    for user in users:
                        notes[user].append(f"{module}: NUSMods lists no classes for this semester.")
                continue
            still_in = [u for u in users if (u, module) not in left_out]
            for group in friend_groups(still_in, shared.get(module, [])):
                choices = build_choices(module, group, classes, configs, optional)
                # Optional classes are added one by one, required ones all together
                for batch in [[c] for c in choices] if optional else [choices]:
                    if not batch or try_add(batch):
                        continue
                    # The group cannot attend together, so plan each person separately
                    for user in group:
                        alone = [
                            c for c in build_choices(module, [user], classes, configs, optional)
                            if c.lesson_type in {b.lesson_type for b in batch}
                        ]
                        if alone and (len(group) == 1 or not try_add(alone)):
                            lunch_is_why = solve(placed + alone, configs, ignore_lunch=True) is not None
                            notes[user].append(explain_failure(alone, optional, lunch_is_why))
                            if not optional:
                                left_out.add((user, module))

    timetables: dict[str, Timetable] = {u: {} for u in configs}
    for choice, option in picked.items():
        for user in choice.users:
            timetables[user].setdefault(choice.module, {})[choice.lesson_type] = option

    for user in configs:
        for module in timetables[user]:
            apart = friends_apart(user, module, timetables, configs, shared)
            if apart:
                conflicts.add((user, module))
                notes[user].append(f"{module}: could not share every class with {', '.join(apart)}.")
    return timetables, notes, conflicts


def explain_failure(choices: list[Choice], optional: bool, lunch_is_why: bool) -> str:
    module = choices[0].module
    label = f"{module} {choices[0].lesson_type} (optional)" if optional else module
    blocked = [c.lesson_type for c in choices if not c.options]
    if blocked:
        return f"{label} left out: no {' or '.join(blocked)} class fits the day limits, time limits and compulsory classes."
    if lunch_is_why:
        return (
            f"{label} left out: Set Lunch is in the way. "
            "It fits if you, and any friends sharing classes with you, turn Set Lunch off."
        )
    return f"{label} left out: no combination was found that avoids clashes and keeps shared classes together."


def friends_apart(
    user: str,
    module: str,
    timetables: dict[str, Timetable],
    configs: dict[str, UserConfig],
    shared: dict[str, list[list[str]]],
) -> list[str]:
    """Friends who asked to share this module with the user but ended up in another class."""
    mine = timetables[user].get(module, {})
    apart = []
    for group in shared.get(module, []):
        for friend in group if user in group else []:
            if friend == user or friend in apart or friend not in configs:
                continue
            if module not in configs[friend].all_modules():
                continue
            theirs = timetables[friend].get(module, {})
            if not theirs or any(theirs[t].class_no != mine[t].class_no for t in mine.keys() & theirs.keys()):
                apart.append(friend)
    return apart
