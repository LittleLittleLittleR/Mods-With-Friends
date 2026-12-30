# Developer guide

This guide is for anyone who wants to change or test Mods With Friends. For setup, see [Run it on your computer](../README.md#run-it-on-your-computer).

- [How the parts fit together](#how-the-parts-fit-together)
- [Where things are](#where-things-are)
- [How planning works](#how-planning-works)
- [API](#api)
- [Testing](#testing)
- [Common changes](#common-changes)
- [Deployment](#deployment)
- [Known limits](#known-limits)

## How the parts fit together

```mermaid
flowchart LR
    subgraph Browser
        page[Web page<br>React]
        storage[(localStorage)]
    end
    api[Backend<br>FastAPI]
    nusmods[NUSMods API]

    page <-->|friends' entries| storage
    page -->|list of modules, for the search box| nusmods
    page -->|POST /api/timetables/options| api
    api -->|classes of each module| nusmods
```

- The backend stores nothing. Each request carries everything needed for a plan, and module data is fetched from NUSMods every time.
- The page keeps what visitors enter in their own browser. It does not keep timetables.
- During development, `npm run dev` sends `/api` requests to `http://localhost:8000`. On Vercel, `vercel.json` does the same job, so the page always calls its own address.

## Where things are

| File | Purpose |
| --- | --- |
| `backend/main.py` | Endpoints, checks on requests, NUSMods requests and NUSMods links |
| `backend/planner.py` | Chooses the classes. It has no web or network code. |
| `frontend/src/App.tsx` | The page: its state, the search and the results |
| `frontend/src/components/` | Parts of the page, such as `FriendCard` and `TimetableGrid` |
| `frontend/src/components/ui/` | Basic controls in the style of shadcn/ui |
| `frontend/src/lib/api.ts` | Calls to the backend and NUSMods, and module search |
| `frontend/src/lib/entries.ts` | Saves and loads what visitors enter |
| `frontend/src/lib/timetable.ts` | Turns a plan into blocks, statistics and reasons |
| `frontend/src/index.css` | Every colour, for the light and dark themes |

## How planning works

A *class* is one group that a student signs up for, such as Tutorial 05, with all its weekly sessions. The planner picks one class for each lesson type of each module.

```mermaid
flowchart TD
    A[Plan each friend alone,<br>module by module] --> B[Merge friends' choices<br>where everyone still fits]
    B --> C[Repeat both steps<br>for optional classes]
    C --> D[Move to preferred days and hours<br>if it costs no module or shared class]
    D --> E[Search again with other goals<br>for up to 3 more options]
```

This order gives the planner its main promises:

- **Sharing never costs a module.** Everyone has a working timetable before any classes are merged, and a merge that does not fit is not made.
- **Earlier modules win.** A module that does not fit with the ones before it is left out, with a note.
- **Sharing beats preferences.** Preferences come after sharing, and are undone if they would split friends.

Every step uses `Search`, a backtracking search. It decides the choice with the fewest classes left first, and drops every class that would clash. To check clashes fast, each class stores its busy time as one large number, with one bit for each 5 minutes of each week. Two classes clash if they have a bit in common. This also means that classes in different weeks do not clash.

The step limits at the top of `planner.py` stop impossible requests from running for too long. When a search reaches its limit, the planner treats it as "does not fit". A result is therefore good, but not proven to be the best.

Skipped lectures take no part in the search. `skipped_lectures()` adds them afterwards, only for display.

## API

With the backend running, <http://localhost:8000/docs> lists the endpoints and lets you try them.

| Endpoint | Reply |
| --- | --- |
| `GET /api` | A greeting, to check that the backend runs |
| `POST /api/timetables` | One timetable for each user |
| `POST /api/timetables/options` | A list of up to 4 plans, each with one timetable for each user. The page uses this one. |

Both `POST` endpoints take the same body. Each username is also a key that holds that user's settings:

```json
{
  "semester": 1,
  "users": ["Ana", "Ben"],
  "Ana": { "modules": ["CS2030S", "CS2040S"], "earliest_start": 600, "strict_limits": false },
  "Ben": { "modules": ["CS2040S"], "skip_lectures": ["CS2040S"] },
  "shared": { "CS2040S": [["Ana", "Ben"]] }
}
```

`shared` lists, for each module, the groups of friends who want to attend together. The words `semester`, `users`, `shared` and `user_configs` cannot be usernames.

### Settings for each user

All settings are optional. Times are minutes from midnight, so 600 is 10:00. Days are numbers from 1 (Monday) to 7 (Sunday).

| Setting | Default | Meaning |
| --- | --- | --- |
| `modules` | `[]` | Module codes, most important first |
| `days_without_class` | `[]` | Days to keep free |
| `earliest_start`, `latest_end` | none | Limits on class times |
| `strict_limits` | `true` | `true` always keeps the three limits above. `false` makes them preferences. The page sends `false` unless the visitor chooses **Must**. |
| `set_lunch` | `false` | Keeps lunch free |
| `lunch_hours` | `1` | Length of lunch, in whole hours |
| `lunch_window` | `[720, 840]` | When lunch may fall |
| `days_without_lunch` | `[]` | Days on which lunch need not be free |
| `skip_lectures` | `[]` | Modules whose lectures the user does not attend |
| `optional_classes` | `{}` | Lesson types to include only if they fit, such as `{"CS2040S": ["Lecture"]}` |
| `compulsory_classes` | `{}` | Classes that the user must have, such as `{"CS2040S": {"Laboratory": "07"}}` |

The web page does not offer `lunch_window`, `days_without_lunch`, `optional_classes` or `compulsory_classes`.

### Replies

Each user's timetable has `username`, `timetable` (their modules, each with its `lessons`), `nusmods_link` and `notes`. A module that was left out has no lessons, and a note gives the reason. Lessons use the NUSMods format, with three more fields:

| Field | Meaning |
| --- | --- |
| `attending` | `false` for a lecture that this user skips |
| `sharedWith` | Friends who attend the same class |
| `skippedBy` | Friends who have the same class but skip it |

Errors come with a `detail` that explains the problem:

| Status | Cause |
| --- | --- |
| 404 | NUSMods does not know one or more of the modules |
| 422 | The request is invalid, for example a misspelt setting or more than 10 users |
| 502 | NUSMods could not be reached or sent an unusable reply |

## Testing

| Command | Folder | What it checks |
| --- | --- | --- |
| `pytest` | `backend/`, with the virtual environment active | Planning rules and API errors |
| `npm test` | `frontend/` | The page, saved entries and timetable layout |
| `npm run build` | `frontend/` | Types, then builds the page into `dist/` |

The tests use made-up modules, so they need no network and do not depend on real timetables. There is no automatic check on pull requests, so run all three commands before you merge.

After a change to the page, also try it by hand in both themes and at phone width.

## Common changes

**Start a new academic year.** Once NUSMods publishes the new year, update it in two places: `ACADEMIC_YEAR` in `backend/main.py` and `MODULE_LIST` in `frontend/src/lib/api.ts`. Update the year in the README too.

**Add a setting for each friend.**

1. Add the field to `UserConfig` in `backend/planner.py`, use it in the planner, and add a test.
2. Add it to `Friend` and `buildRequest` in `frontend/src/lib/api.ts`.
3. Add its default to `newFriend` and its check to `readFriend` in `frontend/src/lib/entries.ts`. Without the check, the setting is lost after a refresh.
4. Add the control to `FriendCard.tsx`.

**Add a kind of option.** Add a ranking to `ALTERNATIVE_RANKS` in `backend/planner.py`, raise the count in `get_timetable_options`, and add a matching goal to `GOALS` in `frontend/src/lib/timetable.ts` so that the page can name it.

**Change the colours.** Edit `frontend/src/index.css` only. Each module gets one of 10 colours, which have a light and a dark version.

## Deployment

The app runs on [Vercel](https://vercel.com) as one project. `vercel.json` sends addresses under `/api` to the backend and all others to the web page.

- Merging into `main` deploys the new version to the live site.
- The project uses the framework preset "Services", with the top folder of the repo as its root directory.
- It needs no environment variables, keys or database.

## Known limits

- Special terms are not supported.
- The planner does not know about vacancies.
- With **Prefer**, options 2 to 4 may miss slightly more preferences than option 1.
- On touch screens, the full details of a class are not available, because they appear only when a mouse points at it.
