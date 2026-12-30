from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import asyncio
import httpx
from pydantic import BaseModel, Field, ValidationError, model_validator, ConfigDict
from typing import Any, Literal

from planner import DAY_MAP, ModuleCode, Planner, Timetable, UserConfig, split_by_user

app = FastAPI()


@app.exception_handler(RequestValidationError)
def report_invalid_request(request, error: RequestValidationError):
    """Like FastAPI's own reply, but without echoing the input, which may not be valid JSON (e.g. NaN)."""
    details = [{"loc": list(map(repr, e["loc"])), "msg": e["msg"], "type": e["type"]} for e in error.errors()]
    return JSONResponse(status_code=422, content={"detail": details})


# Update this once a year, when NUSMods publishes the next academic year
ACADEMIC_YEAR = "2026-2027"
NUSMODS_API = f"https://api.nusmods.com/v2/{ACADEMIC_YEAR}/modules/{{moduleCode}}.json"

# Lesson types as NUSMods shortens them in share links
LESSON_TYPE_ABBREV = {
    "Design Lecture": "DLEC",
    "Laboratory": "LAB",
    "Lecture": "LEC",
    "Packaged Lecture": "PLEC",
    "Packaged Tutorial": "PTUT",
    "Recitation": "REC",
    "Sectional Teaching": "SEC",
    "Seminar-Style Module Class": "SEM",
    "Tutorial": "TUT",
    "Tutorial Type 2": "TUT2",
    "Workshop": "WS",
}


# ---------- request / response models ----------

class TimetableRequest(BaseModel):
    """
    Accepts a flat CONFIG-style body where each username is a top-level key:

    {
        "semester": 1,
        "users": ["A", "B"],
        "A": { <UserConfig fields> },
        "B": { <UserConfig fields> },
        "shared": {
            "CS2107": [["A", "B"]]
        }
    }
    """
    model_config = ConfigDict(extra="allow")

    semester: int = 1
    users: list[str] = Field(max_length=10)
    shared: dict[ModuleCode, list[list[str]]] = {}
    user_configs: dict[str, UserConfig] = {}

    @model_validator(mode="before")
    @classmethod
    def parse_user_configs(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        users = data.get("users", [])
        if not isinstance(users, list) or not all(isinstance(u, str) for u in users):
            return data  # the field checks below report this
        reserved = [u for u in users if u in cls.model_fields]
        if reserved:
            raise ValueError(f"'{reserved[0]}' cannot be used as a username")
        user_configs: dict[str, Any] = {}
        for username in users:
            if username in data:
                user_configs[username] = data[username]
        # Inject parsed user_configs so the field is populated
        result = dict(data)
        result["user_configs"] = user_configs
        return result

    def get_user_config(self, username: str) -> UserConfig:
        return self.user_configs.get(username, UserConfig())


class Lesson(BaseModel):
    """One weekly session, as NUSMods describes it."""
    classNo: str
    startTime: str = Field(pattern=r"^\d{4}$")
    endTime: str = Field(pattern=r"^\d{4}$")
    weeks: list[int] | dict[str, Any]        # a dict is a date range, used in special terms
    day: Literal[tuple(DAY_MAP)]
    lessonType: str
    venue: str


class SemesterData(BaseModel):
    semester: int
    timetable: list[Lesson] = []


class NusmodsModule(BaseModel):
    title: str = ""
    semesterData: list[SemesterData] = []


class PlannedLesson(Lesson):
    attending: bool = True                   # False for a lecture that this user skips
    sharedWith: list[str] = []               # friends who attend this same class
    skippedBy: list[str] = []                # friends who have this same class but skip it


class ModuleTimetable(BaseModel):
    moduleCode: str
    title: str
    lessons: list[PlannedLesson]
    sharedConflict: bool | None = None


class UserTimetable(BaseModel):
    username: str
    timetable: list[ModuleTimetable]
    nusmods_link: str | None = None
    notes: list[str] = []                    # anything that could not be met, and why


# ---------- helpers ----------

async def fetch_module(client: httpx.AsyncClient, module_code: str) -> NusmodsModule:
    url = NUSMODS_API.format(moduleCode=module_code)
    print(f"Fetching {module_code} from NUSMods...")
    print(f"URL: {url}")
    try:
        response = await client.get(url, timeout=15)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not reach NUSMods. Please try again later.")
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Module '{module_code}' not found on NUSMods.")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"NUSMods returned an error for '{module_code}'.")
    try:
        return NusmodsModule.model_validate_json(response.content)
    except ValidationError:
        raise HTTPException(status_code=502, detail=f"NUSMods sent an unreadable reply for '{module_code}'.")


def extract_lessons(module: NusmodsModule, semester: int) -> list[dict]:
    for semester_data in module.semesterData:
        if semester_data.semester == semester:
            return [lesson.model_dump() for lesson in semester_data.timetable]
    return []


def nusmods_link(lessons_by_module: dict[str, list[dict]], raw: dict[str, list[dict]], semester: int) -> str | None:
    """Build a NUSMods share link, where each lesson is its position in the module's raw list."""
    if not lessons_by_module:
        return None
    params = []
    for module, lessons in lessons_by_module.items():
        positions: dict[str, list[str]] = {}
        for position, lesson in enumerate(raw[module]):
            if lesson in lessons:
                lesson_type = lesson["lessonType"]
                abbrev = LESSON_TYPE_ABBREV.get(lesson_type, lesson_type)
                positions.setdefault(abbrev, []).append(str(position))
        params.append(f"{module}=" + ";".join(f"{t}:({','.join(p)})" for t, p in sorted(positions.items())))
    return f"https://nusmods.com/timetable/sem-{semester}/share?{'&'.join(params)}"


# ---------- endpoints ----------
# They all start with /api, because vercel.json sends only those addresses to this backend

@app.get("/api")
def read_root():
    return {"message": "Hello from Mods With Friends backend!"}


@app.post("/api/timetables")
async def get_timetables(request: TimetableRequest) -> list[UserTimetable]:
    """One timetable for each user."""
    return (await plan(request, count=1))[0]


@app.post("/api/timetables/options")
async def get_timetable_options(request: TimetableRequest) -> list[list[UserTimetable]]:
    """Up to 4 plans to compare. Each plan has one timetable for each user."""
    return await plan(request, count=4)


async def plan(request: TimetableRequest, count: int) -> list[list[UserTimetable]]:
    configs = {username: request.get_user_config(username) for username in request.users}
    module_codes = sorted({code for config in configs.values() for code in config.all_modules()})

    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(
            *[fetch_module(client, code) for code in module_codes],
            return_exceptions=True,
        )

    not_found = []
    for code, result in zip(module_codes, results):
        if isinstance(result, HTTPException) and result.status_code == 404:
            not_found.append(code)
        elif isinstance(result, BaseException):
            raise result
    if not_found:
        raise HTTPException(
            status_code=404,
            detail=f"The following module(s) were not found on NUSMods: {', '.join(not_found)}",
        )

    titles = {code: module.title for code, module in zip(module_codes, results)}
    raw_lessons = {code: extract_lessons(module, request.semester) for code, module in zip(module_codes, results)}
    # Planning can take seconds for big groups, so run it in a thread to keep the server responsive
    planner = Planner(configs, raw_lessons, request.shared)

    def find_plans():
        planner.run()
        return planner.options(count)

    # Planning can take seconds for big groups, so run it in a thread to keep the server responsive
    plans = await asyncio.to_thread(find_plans)
    replies = []
    for picks in plans:
        timetables = split_by_user(picks, configs)
        skipped = planner.skipped_lectures(timetables)
        replies.append([
            describe_timetable(user, timetables, skipped, planner, titles, raw_lessons, request.semester)
            for user in configs
        ])
    return replies


def describe_timetable(
    user: str,
    timetables: dict[str, Timetable],
    skipped: dict[str, Timetable],
    planner: Planner,
    titles: dict[str, str],
    raw_lessons: dict[str, list[dict]],
    semester: int,
) -> UserTimetable:
    """Turn one user's part of a plan into the reply format."""
    notes = planner.notes[user] + planner.preference_notes(user, timetables[user])
    modules = []
    for module in planner.configs[user].all_modules():
        lessons = []
        for source in (timetables, skipped):
            for lesson_type, option in source[user].get(module, {}).items():
                going, not_going = (
                    [f for f in planner.configs if f != user and plan[f].get(module, {}).get(lesson_type) is option]
                    for plan in (timetables, skipped)
                )
                lessons += [
                    PlannedLesson(**session, attending=source is timetables, sharedWith=going, skippedBy=not_going)
                    for session in option.sessions
                ]
        apart = planner.friends_apart(user, module, timetables) if lessons else []
        if apart:
            notes.append(f"{module}: could not share every class with {', '.join(apart)}.")
        # sharedConflict is None when the module was left out
        modules.append(ModuleTimetable(
            moduleCode=module, title=titles[module], lessons=lessons, sharedConflict=bool(apart) if lessons else None,
        ))
    chosen = {m.moduleCode: [lesson.model_dump(include=set(Lesson.model_fields)) for lesson in m.lessons] for m in modules}
    return UserTimetable(
        username=user, timetable=modules, nusmods_link=nusmods_link(chosen, raw_lessons, semester), notes=notes,
    )
