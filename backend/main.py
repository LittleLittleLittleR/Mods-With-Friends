from fastapi import FastAPI, HTTPException
import asyncio
import httpx
from pydantic import BaseModel, model_validator, ConfigDict
from typing import Any

from planner import UserConfig, plan_timetables

app = FastAPI()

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
    users: list[str]
    shared: dict[str, list[list[str]]] = {}
    user_configs: dict[str, UserConfig] = {}

    @model_validator(mode="before")
    @classmethod
    def parse_user_configs(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        users = data.get("users", [])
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
    classNo: str
    startTime: str
    endTime: str
    weeks: list[int] | dict[str, Any]        # a dict is a date range, used in special terms
    day: str
    lessonType: str
    venue: str


class ModuleTimetable(BaseModel):
    moduleCode: str
    title: str
    lessons: list[Lesson]
    sharedConflict: bool | None = None


class UserTimetable(BaseModel):
    username: str
    timetable: list[ModuleTimetable]
    nusmods_link: str | None = None
    notes: list[str] = []                    # anything that could not be met, and why


# ---------- helpers ----------

async def fetch_module(client: httpx.AsyncClient, module_code: str) -> dict:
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
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail=f"NUSMods sent an unreadable reply for '{module_code}'.")


def extract_lessons(module_data: dict, semester: int) -> list[dict]:
    for sem_data in module_data.get("semesterData", []):
        if sem_data["semester"] == semester:
            return sem_data.get("timetable", [])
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

@app.get("/")
def read_root():
    return {"message": "Hello from Mods With Friends backend!"}


@app.post("/timetables", response_model=list[UserTimetable])
async def get_timetables(request: TimetableRequest):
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

    titles = {code: data.get("title", "") for code, data in zip(module_codes, results)}
    raw_lessons = {code: extract_lessons(data, request.semester) for code, data in zip(module_codes, results)}
    # Planning can take seconds for big groups, so run it in a thread to keep the server responsive
    timetables, notes, conflicts = await asyncio.to_thread(plan_timetables, configs, raw_lessons, request.shared)

    response = []
    for username, config in configs.items():
        lessons_by_module = {
            module: [s for option in timetables[username].get(module, {}).values() for s in option.sessions]
            for module in config.all_modules()
        }
        response.append(UserTimetable(
            username=username,
            timetable=[
                ModuleTimetable(
                    moduleCode=module,
                    title=titles[module],
                    lessons=[Lesson(**lesson) for lesson in lessons],
                    # None when the module was left out, True when friends could not be put together
                    sharedConflict=(username, module) in conflicts if lessons else None,
                )
                for module, lessons in lessons_by_module.items()
            ],
            nusmods_link=nusmods_link(lessons_by_module, raw_lessons, request.semester),
            notes=notes[username],
        ))
    return response
