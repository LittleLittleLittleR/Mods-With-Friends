/** Talks to our backend, which plans timetables, and to NUSMods, for the list of modules. */

const BACKEND = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

// Update this once a year, together with ACADEMIC_YEAR in backend/main.py
const MODULE_LIST = 'https://api.nusmods.com/v2/2026-2027/moduleList.json'

export interface Lesson {
  classNo: string
  /** For example "0900" */
  startTime: string
  endTime: string
  weeks: number[] | Record<string, unknown>
  day: string
  lessonType: string
  venue: string
  /** Friends who attend this same class */
  sharedWith: string[]
}

export interface UserTimetable {
  username: string
  timetable: { moduleCode: string; title: string; lessons: Lesson[] }[]
  nusmods_link: string | null
  /** Anything that could not be met, and why */
  notes: string[]
}

/** One option: a timetable for each friend */
export type Plan = UserTimetable[]

export interface Friend {
  id: number
  name: string
  modules: string[]
  setLunch: boolean
  lunchHours: number
}

export interface ModuleInfo {
  moduleCode: string
  title: string
  semesters: number[]
}

/** The body for POST /timetables/options. `together` lists the modules that friends want to share. */
export function buildRequest(semester: number, friends: Friend[], together: string[]) {
  const names = (code: string) => friends.filter((f) => f.modules.includes(code)).map((f) => f.name.trim())
  return {
    ...Object.fromEntries(
      friends.map((f) => [f.name.trim(), { modules: f.modules, set_lunch: f.setLunch, lunch_hours: f.lunchHours }]),
    ),
    semester,
    users: friends.map((f) => f.name.trim()),
    shared: Object.fromEntries(together.map((code) => [code, [names(code)]])),
  }
}

export async function findPlans(request: ReturnType<typeof buildRequest>): Promise<Plan[]> {
  let response: Response
  try {
    response = await fetch(`${BACKEND}/timetables/options`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      signal: AbortSignal.timeout(60_000),
    })
  } catch {
    throw new Error('Could not reach the planner. Check that the backend is running.')
  }
  const body = await response.json().catch(() => null)
  if (response.ok && body) return body
  // FastAPI sends a sentence for our own errors, and a list for requests it rejects
  const detail = body?.detail
  if (typeof detail === 'string') throw new Error(detail)
  if (Array.isArray(detail)) throw new Error(detail.map((d) => d.msg.replace('Value error, ', '')).join('. '))
  throw new Error('Something went wrong while planning. Please try again.')
}

export async function fetchModuleList(): Promise<ModuleInfo[]> {
  const response = await fetch(MODULE_LIST)
  if (!response.ok) throw new Error('NUSMods did not send its module list')
  return response.json()
}

/** Modules in this semester that match the search: codes that start with it first, then titles that contain it. */
export function searchModules(list: ModuleInfo[], semester: number, query: string, taken: string[]) {
  const text = query.trim().toLowerCase()
  if (!text) return []
  const code = text.replaceAll(' ', '') // so that "cs 2100" finds CS2100
  const offered = list.filter((m) => m.semesters.includes(semester) && !taken.includes(m.moduleCode))
  const byCode = offered.filter((m) => m.moduleCode.toLowerCase().startsWith(code))
  const byTitle = offered.filter((m) => !byCode.includes(m) && m.title.toLowerCase().includes(text))
  return [...byCode, ...byTitle].slice(0, 20)
}
