"""
Chooses classes for a group of friends. Pure logic: no web or network code.

How it works:
1. Plan each user alone, adding their modules in the order they listed them. A module
   that cannot fit with that user's earlier ones is left out, and a note says why.
2. Bring friends together: merge their choices of class wherever everyone still fits.
3. Do both steps again for optional classes, which must not disturb the rest.
   Lectures that a user skips take no part in this, so they never limit a plan.
4. Move to classes on the days and at the hours that users prefer, wherever that costs
   nobody a module or a friend.
Every step uses the same backtracking search, which never allows a clash.
"""
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Maps NUSMods day strings to weekday numbers (Monday = 1)
DAY_MAP = {day: number for number, day in enumerate(DAYS, start=1)}

MAX_WEEKS = 54

# The lesson types that a student can skip and watch as recordings
LECTURE_TYPES = {"Lecture", "Packaged Lecture", "Design Lecture"}

# Limits on search steps, so that impossible requests still return quickly
MAX_SEARCH_STEPS = 3000         # for one search
MAX_SHARING_STEPS = 8_000       # for all searches that try to bring friends together
MAX_PREFERENCE_STEPS = 8_000    # for all searches that try to meet preferences

# Accepts " cs2100 " and turns it into "CS2100"
ModuleCode = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^\s*[A-Za-z0-9]+\s*$")]


class UserConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt setting is an error, not ignored

    modules: list[ModuleCode] = []
    earliest_start: int | None = None        # minutes from midnight, e.g. 10*60 = 600
    latest_end: int | None = None            # minutes from midnight, e.g. 18*60 = 1080
    strict_limits: bool = True               # False makes earliest_start, latest_end and days_without_class preferences
    set_lunch: bool = False                  # "Set Lunch": on keeps lunch free, off lets lessons run through it
    lunch_hours: int = Field(default=1, ge=1)     # length of lunch, in blocks of 1 hour
    lunch_window: list[int] = [12 * 60, 14 * 60]  # lunch falls within [start_min, end_min]
    days_without_lunch: list[int] = []       # weekday numbers (1=Mon … 5=Fri)
    days_without_class: list[int] = []       # weekday numbers with no classes allowed
    optional_classes: dict[ModuleCode, list[str]] = {} # module -> [lessonTypes]
    skip_lectures: list[ModuleCode] = []     # modules whose lectures the user does not attend
    compulsory_classes: dict[ModuleCode, dict[str, str]] = {} # module -> {lessonType -> classNo}

    @model_validator(mode="after")
    def check_lunch(self):
        if len(self.lunch_window) != 2 or self.lunch_window[1] - self.lunch_window[0] < self.lunch_hours * 60:
            raise ValueError("lunch_window must be [start, end] and long enough for lunch_hours")
        return self

    @model_validator(mode="after")
    def check_module_count(self):
        if len(self.all_modules()) > 15:
            raise ValueError("a user can have at most 15 modules")
        return self

    def all_modules(self) -> list[str]:
        """Listed modules, then any that only appear in compulsory_classes."""
        return list(dict.fromkeys([*self.modules, *self.compulsory_classes]))


@dataclass(eq=False)
class ClassOption:
    """One class a student can sign up for, with ALL of its weekly sessions."""
    class_no: str
    sessions: list[dict]

    @cached_property
    def busy(self) -> int:
        """Occupied time as a number with one bit per 5 minutes of each week, so clashes are fast to check."""
        bits = 0
        for session in self.sessions:
            start = time_str_to_minutes(session["startTime"]) // 5
            end = -(-time_str_to_minutes(session["endTime"]) // 5)
            # NUSMods gives some weeks as a date range instead of a list; count those as every week
            weeks = session["weeks"] if isinstance(session["weeks"], list) else range(MAX_WEEKS)
            for week in weeks:
                first_bit = (week * 7 + DAY_MAP[session["day"]]) * (24 * 60 // 5) + start
                bits |= ((1 << (end - start)) - 1) << first_bit
        return bits

    @cached_property
    def days(self) -> set[int]:
        return {DAY_MAP[s["day"]] for s in self.sessions}


@dataclass(eq=False)
class Choice:
    """One decision: which class of this lesson type these users attend together."""
    module: str
    lesson_type: str
    users: list[str]
    options: list[ClassOption]


# A finished plan, before it is split up by user
Picks = dict[Choice, ClassOption]

# Scores a class for a choice, given the classes its users already have. Lowest is tried first.
Rank = Callable[[Choice, ClassOption, list[ClassOption]], float]

# Each user's result: module -> lessonType -> chosen class
Timetable = dict[str, dict[str, ClassOption]]


# ---------- time checks ----------

def time_str_to_minutes(time_str: str) -> int:
    """Convert a HHMM string (e.g. '0830') to minutes from midnight."""
    return int(time_str[:2]) * 60 + int(time_str[2:])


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

def outside_limits(option: ClassOption, config: UserConfig) -> list[dict]:
    """The sessions that fall outside a user's class days and hours."""
    return [
        s for s in option.sessions
        if DAY_MAP[s["day"]] in config.days_without_class
        or (config.earliest_start is not None and time_str_to_minutes(s["startTime"]) < config.earliest_start)
        or (config.latest_end is not None and time_str_to_minutes(s["endTime"]) > config.latest_end)
    ]


def is_allowed(option: ClassOption, lesson_type: str, module: str, config: UserConfig) -> bool:
    """Check one class against a user's compulsory classes and strict limits."""
    pinned = config.compulsory_classes.get(module, {}).get(lesson_type)
    if pinned is not None and option.class_no != pinned:
        return False
    return not (config.strict_limits and outside_limits(option, config))


def group_classes(lessons: list[dict]) -> dict[str, list[ClassOption]]:
    """Group raw NUSMods lessons into classes: lessonType -> classes of that type."""
    classes: dict[str, dict[str, ClassOption]] = {}
    for lesson in lessons:
        by_number = classes.setdefault(lesson["lessonType"], {})
        by_number.setdefault(lesson["classNo"], ClassOption(lesson["classNo"], [])).sessions.append(lesson)
    return {lesson_type: list(by_number.values()) for lesson_type, by_number in classes.items()}


# ---------- search ----------

def independent_parts(choices: Iterable[Choice]) -> list[list[Choice]]:
    """Split choices into parts with no users in common. These cannot affect each other."""
    parts: list[tuple[set[str], list[Choice]]] = []
    for choice in choices:
        users, part, others = set(choice.users), [choice], []
        for other_users, other in parts:
            if users & other_users:
                users, part = users | other_users, other + part
            else:
                others.append((other_users, other))
        parts = [*others, (users, part)]
    return [part for _, part in parts]


class Search:
    """
    Backtracking search for one class per choice, with no clashes and with lunch kept
    free for users who set it.
    """

    def __init__(
        self,
        configs: dict[str, UserConfig],
        rank: Rank,
        max_steps: int = MAX_SEARCH_STEPS,
        ignore_lunch: bool = False,
    ):
        self.configs = configs
        self.rank = rank
        self.steps_left = max_steps
        self.ignore_lunch = ignore_lunch

    def run(self, choices: list[Choice]) -> Picks | None:
        """Returns None if there is no solution, or none was found within the step limit."""
        return self._solve({c: c.options for c in choices}, {})

    def _solve(self, remaining: dict[Choice, list[ClassOption]], taken: dict[str, list[ClassOption]]) -> Picks | None:
        found: Picks = {}
        for part in independent_parts(remaining):
            result = self._solve_part({c: remaining[c] for c in part}, taken)
            if result is None:
                return None
            found |= result
        return found

    def _solve_part(self, part: dict[Choice, list[ClassOption]], taken: dict[str, list[ClassOption]]) -> Picks | None:
        # Decide the choice with the fewest options left first: dead ends show up sooner
        choice = min(part, key=lambda c: len(part[c]))
        already = [o for u in choice.users for o in taken.get(u, [])]
        for option in sorted(part[choice], key=lambda o: self.rank(choice, o, already)):
            self.steps_left -= 1
            if self.steps_left < 0:
                return None
            now_taken = taken | {u: [*taken.get(u, []), option] for u in choice.users}
            if not self.ignore_lunch and not all(self._keeps_lunch(u, option, now_taken[u]) for u in choice.users):
                continue
            # Remove every class that would now clash for somebody
            narrowed = {
                c: [o for o in options if not o.busy & option.busy] if set(c.users) & set(choice.users) else options
                for c, options in part.items() if c is not choice
            }
            if all(narrowed.values()):
                rest = self._solve(narrowed, now_taken)
                if rest is not None:
                    return {choice: option} | rest
        return None

    def _keeps_lunch(self, user: str, new: ClassOption, taken: list[ClassOption]) -> bool:
        sessions = [s for option in taken for s in option.sessions]
        return all(has_lunch(sessions, day, self.configs[user]) for day in new.days)


# ---------- planning ----------

class Planner:
    """Builds one plan step by step. A step that would break the plan is not taken."""

    def __init__(
        self,
        configs: dict[str, UserConfig],
        lessons_by_module: dict[str, list[dict]],
        shared: dict[str, list[list[str]]],
    ):
        self.configs = configs
        self.classes = {module: group_classes(lessons) for module, lessons in lessons_by_module.items()}
        self.shared = shared
        self.picks: Picks = {}
        self.notes: dict[str, list[str]] = {u: [] for u in configs}
        self.steps_left = 0     # for the searches in improve()

    def run(self) -> None:
        for optional in (False, True):
            for user, config in self.configs.items():
                for module in config.all_modules():
                    self.add_module(user, module, optional)
            self.bring_friends_together()
        self.meet_preferences()

    def change(self, new: list[Choice], instead_of: Sequence[Choice] = (), max_steps: int = MAX_SEARCH_STEPS) -> bool:
        """Add choices, possibly replacing others, if everything still fits. Earlier picks may move."""
        kept = [c for c in self.picks if c not in instead_of]
        affected = [c for part in independent_parts(kept + new) if any(c in part for c in new) for c in part]
        search = Search(self.configs, self.current_classes_first(), max_steps)
        found = search.run(affected)
        self.steps_left -= max_steps - max(search.steps_left, 0)
        if found is None:
            return False
        self.picks = {c: self.picks[c] for c in kept if c not in found} | found
        return True

    def improve(self, new: list[Choice], instead_of: Sequence[Choice]) -> bool:
        """Like change(), but gives up once self.steps_left runs out."""
        return self.change(new, instead_of, min(MAX_SEARCH_STEPS, self.steps_left))

    def current_classes_first(self) -> Rank:
        """Try classes that this user or a friend already has first. This also makes the search fast."""
        current = {(c.module, c.lesson_type, o.class_no) for c, o in self.picks.items()}
        return lambda choice, option, taken: (choice.module, choice.lesson_type, option.class_no) not in current

    def add_module(self, user: str, module: str, optional: bool) -> None:
        """Add a module's required classes all together, or its optional classes one by one."""
        optional_types = self.configs[user].optional_classes.get(module, [])
        choices = [
            self.make_choice(module, lesson_type, [user])
            for lesson_type in self.attended_types(user, module) if (lesson_type in optional_types) == optional
        ]
        if not optional:
            self.check_settings(user, module)
            if choices and not self.change(choices):
                self.notes[user].append(f"{module} left out: {self.explain_failure(user, choices)}")
            return
        was_left_out = not set(self.attended_types(user, module)) <= set(optional_types) and not self.has_module(user, module)
        for choice in choices if not was_left_out else []:
            if not self.change([choice]):
                reason = self.explain_failure(user, [choice])
                self.notes[user].append(f"{module} {choice.lesson_type} (optional) left out: {reason}")

    def attended_types(self, user: str, module: str) -> list[str]:
        """The module's lesson types, without lectures if the user skips them."""
        skips = module in self.configs[user].skip_lectures
        return [t for t in self.classes[module] if not (skips and t in LECTURE_TYPES)]

    def has_module(self, user: str, module: str) -> bool:
        return any(c.module == module and user in c.users for c in self.picks)

    def check_settings(self, user: str, module: str) -> None:
        """Add notes about a module without classes, or settings for lesson types it does not have."""
        types, config = self.classes[module], self.configs[user]
        if not types:
            self.notes[user].append(f"{module}: NUSMods lists no classes for this semester.")
        elif {*config.optional_classes.get(module, []), *config.compulsory_classes.get(module, {})} - set(types):
            self.notes[user].append(
                f"{module}: a setting was ignored because it names an unknown lesson type. It has: {', '.join(types)}."
            )

    def explain_failure(self, user: str, choices: list[Choice]) -> str:
        blocked = [c.lesson_type for c in choices if not c.options]
        if blocked:
            return f"no {' or '.join(blocked)} class fits your limits."
        own = [self.make_choice(c.module, c.lesson_type, [user]) for c in self.picks if user in c.users]
        if Search(self.configs, self.current_classes_first(), ignore_lunch=True).run(own + choices) is not None:
            return "it only fits with Set Lunch turned off."
        config = self.configs[user]
        limited = config.strict_limits and (config.days_without_class or config.earliest_start or config.latest_end)
        where = " within your limits" if limited else ""
        return f"no combination was found that avoids clashes with your other modules{where}."

    def make_choice(self, module: str, lesson_type: str, users: list[str]) -> Choice:
        """Keep the classes that all these users can attend, and only one of any held at the same times."""
        by_times: dict[int, ClassOption] = {}
        for option in self.classes[module][lesson_type]:
            if all(is_allowed(option, lesson_type, module, self.configs[u]) for u in users):
                by_times.setdefault(option.busy, option)
        return Choice(module, lesson_type, users, list(by_times.values()))

    def bring_friends_together(self) -> None:
        """Merge the choices of friends who asked to share a module, as far as everyone still fits."""
        self.steps_left = MAX_SHARING_STEPS
        bundles = []
        for module, groups in self.shared.items():
            for lesson_type in self.classes.get(module, {}):
                choices = [c for c in self.picks if (c.module, c.lesson_type) == (module, lesson_type)]
                for group in merge_overlapping(groups):
                    bundles.append([c for c in choices if group & set(c.users)])
        bundles = [b for b in bundles if len(b) > 1]

        # Often everyone can share everything, which one search can settle
        if self.merge(bundles):
            return
        for bundle in bundles:
            if self.merge([bundle]):
                continue
            # Not everyone can attend together, so let each join the first friends they can
            teams = [bundle[0]]
            for choice in bundle[1:]:
                for number, team in enumerate(teams):
                    if merged := self.merge([[team, choice]]):
                        teams[number] = merged[0]
                        break
                else:
                    teams.append(choice)

    def merge(self, bundles: list[list[Choice]]) -> list[Choice] | None:
        """Replace each bundle with one choice for all its users. Returns None if that does not fit."""
        merged = [
            self.make_choice(b[0].module, b[0].lesson_type, list(dict.fromkeys(u for c in b for u in c.users)))
            for b in bundles
        ]
        if not all(c.options for c in merged):
            return None
        return merged if self.improve(merged, instead_of=[c for b in bundles for c in b]) else None

    def missed(self, choice: Choice, option: ClassOption) -> int:
        """How many sessions fall outside the preferences of the users who attend them."""
        return sum(len(outside_limits(option, self.configs[u])) for u in choice.users)

    def meet_preferences(self) -> None:
        """Narrow each choice to the classes that miss the fewest preferences, as far as everyone still fits."""
        self.steps_left = MAX_PREFERENCE_STEPS
        narrowed: dict[Choice, list[Choice]] = {}   # each choice's narrower versions, best first
        for choice in self.picks:
            levels = sorted({self.missed(choice, o) for o in choice.options})
            if len(levels) > 1:
                narrowed[choice] = [
                    replace(choice, options=[o for o in choice.options if self.missed(choice, o) <= level])
                    for level in levels[:-1]
                ]
        before, missed, apart = self.picks, self.total_missed(), self.all_apart()
        # Often every choice can have its best classes, which one search can settle
        if not self.improve([versions[0] for versions in narrowed.values()], list(narrowed)):
            for choice, versions in narrowed.items():
                any(self.improve([version], [choice]) for version in versions)
        # Rarely, moving classes one by one does more harm than good
        if self.total_missed() > missed or not self.all_apart() <= apart:
            self.picks = before

    def total_missed(self) -> int:
        return sum(self.missed(choice, option) for choice, option in self.picks.items())

    def all_apart(self) -> set[tuple[str, str, str]]:
        """Every (user, module, friend) where the friends asked to share but do not."""
        timetables = split_by_user(self.picks, self.configs)
        return {(u, m, f) for u in self.configs for m in timetables[u] for f in self.friends_apart(u, m, timetables)}

    def preference_notes(self, user: str, timetable: Timetable) -> list[str]:
        """Say which of the user's classes miss a preference, and why."""
        config = self.configs[user]
        own = [(module, kind, option) for module, kinds in timetable.items() for kind, option in kinds.items()]
        notes = []
        for module, lesson_type, option in own:
            if not (outside := outside_limits(option, config)):
                continue
            # Plan this user alone, with a better class here and no worse class elsewhere
            alone = []
            for m, t, current in own:
                choice, most = self.make_choice(m, t, [user]), len(outside_limits(current, config))
                if current is option:
                    most -= 1
                alone.append(replace(choice, options=[o for o in choice.options if len(outside_limits(o, config)) <= most]))
            if not all(c.options for c in alone):
                reason = "no other class suits you better"
            elif Search(self.configs, self.current_classes_first()).run(alone) is not None:
                shares = any(user in c.users and len(c.users) > 1 for c in self.picks)
                reason = "this keeps you with friends" if shares else "no better mix was found"
            else:
                reason = f"the better ones clash with your other classes{' or lunch' if config.set_lunch else ''}"
            times = " and ".join(dict.fromkeys(
                f"{s['day']} {s['startTime'][:2]}:{s['startTime'][2:]} to {s['endTime'][:2]}:{s['endTime'][2:]}" for s in outside
            ))
            notes.append(f"{module} {lesson_type} is on {times}: {reason}.")
        return notes

    def options(self, count: int) -> list[Picks]:
        """The plan, then up to count - 1 different ones that keep the same modules and sharing."""
        plans = [self.picks]
        for rank in ALTERNATIVE_RANKS:
            other = Search(self.configs, rank).run(list(self.picks))
            if other is not None and all(
                any(other[c].busy != plan[c].busy for c in other) for plan in plans
            ):
                plans.append(other)
        return plans[:count]

    def sharing_with(self, user: str, module: str) -> set[str]:
        """Friends who asked to share this module with the user."""
        return {f for group in self.shared.get(module, []) if user in group for f in group} - {user}

    def skipped_lectures(self, timetables: dict[str, Timetable]) -> dict[str, Timetable]:
        """
        The lectures that users do not go to, only for showing in their timetables. Where there are several
        classes, take the one friends are in, then the one that fits the user best.
        """
        skipped: dict[str, Timetable] = {u: {} for u in self.configs}
        for user, config in self.configs.items():
            busy = 0
            for option in (o for kinds in timetables[user].values() for o in kinds.values()):
                busy |= option.busy
            for module in config.all_modules():
                attended = self.attended_types(user, module)
                if attended and module not in timetables[user]:
                    continue  # the module was left out
                pinned = config.compulsory_classes.get(module, {})
                for lesson_type in [t for t in self.classes[module] if t not in attended]:
                    friends = [
                        o.class_no for f in self.sharing_with(user, module)
                        for o in (timetables[f].get(module, {}).get(lesson_type), skipped[f].get(module, {}).get(lesson_type))
                        if o is not None
                    ]
                    best = min(self.classes[module][lesson_type], key=lambda o: (
                        o.class_no != pinned.get(lesson_type, o.class_no),
                        -friends.count(o.class_no), bool(o.busy & busy), len(outside_limits(o, config)),
                    ))
                    skipped[user].setdefault(module, {})[lesson_type] = best
                    busy |= best.busy
        return skipped

    def friends_apart(self, user: str, module: str, timetables: dict[str, Timetable]) -> list[str]:
        """Friends who asked to share this module with the user but are not in all the same classes."""
        mine = timetables[user].get(module, {})
        friends = self.sharing_with(user, module)
        return [
            f for f, config in self.configs.items()
            if f in friends and module in config.all_modules() and (
                # Someone who skips lectures may have nothing to attend, which does not count as being apart
                (module not in timetables[f] and self.attended_types(f, module))
                or any(o.class_no != mine[t].class_no for t, o in timetables[f].get(module, {}).items() if t in mine)
            )
        ]


# Ways to order classes that lead to noticeably different timetables
ALTERNATIVE_RANKS = [
    # Fewer days on campus
    lambda choice, option, taken: len(option.days - {d for o in taken for d in o.days}),
    # Later starts
    lambda choice, option, taken: -min(time_str_to_minutes(s["startTime"]) for s in option.sessions),
    # Earlier finishes
    lambda choice, option, taken: max(time_str_to_minutes(s["endTime"]) for s in option.sessions),
]


def merge_overlapping(groups: list[list[str]]) -> list[set[str]]:
    """If A shares with B, and B with C, then all three attend together."""
    merged: list[set[str]] = []
    for group in groups:
        touching = [m for m in merged if m & set(group)]
        merged = [m for m in merged if m not in touching] + [set(group).union(*touching)]
    return merged


def split_by_user(picks: Picks, users: Iterable[str]) -> dict[str, Timetable]:
    timetables: dict[str, Timetable] = {u: {} for u in users}
    for choice, option in picks.items():
        for user in choice.users:
            timetables[user].setdefault(choice.module, {})[choice.lesson_type] = option
    return timetables
