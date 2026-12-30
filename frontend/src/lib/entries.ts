/** What visitors enter on the page. It is kept in their own browser, so that it survives a refresh. */
import type { Friend } from './api'

const KEY = 'entries'

// The backend's limits
export const MAX_FRIENDS = 10
export const MAX_MODULES = 15

export const MAX_NAME_LENGTH = 30
/** The hours that friends can choose to start from and to end by */
export const START_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18]
export const END_HOURS = [12, 13, 14, 15, 16, 17, 18, 19, 20, 21]

export interface Entries {
  semester: number
  friends: Friend[]
  /** Modules that friends chose not to take together */
  apart: string[]
}

export const newFriend = (id: number): Friend => ({
  id, name: `Friend ${id}`, modules: [], skipLectures: [],
  setLunch: false, lunchHours: 1,
  daysOff: [], earliestStart: null, latestEnd: null, strict: false,
})

export const newEntries = (): Entries => ({ semester: 1, friends: [newFriend(1), newFriend(2)], apart: [] })

/** Whether nothing has been entered yet */
export const isUntouched = (entries: Entries) => JSON.stringify(entries) === JSON.stringify(newEntries())

export function saveEntries(entries: Entries) {
  try {
    if (isUntouched(entries)) localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, JSON.stringify(entries))
  } catch {
    // The browser blocks storage or it is full, so the entries last until the page is closed
  }
}

/** The saved entries, or new ones when there are none or they cannot be read */
export function loadEntries(): Entries {
  try {
    return readEntries(JSON.parse(localStorage.getItem(KEY) ?? 'null'))
  } catch {
    return newEntries()
  }
}

// Saved data can be damaged, or come from an older version of this page. So each value below is checked,
// and only the ones that the page cannot use are replaced.

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

/** The items of a list that pass the check, each one once */
const readList = <T>(value: unknown, isValid: (item: unknown) => item is T): T[] =>
  Array.isArray(value) ? [...new Set(value.filter(isValid))] : []

const isModuleCode = (value: unknown): value is string => typeof value === 'string' && /^[A-Z0-9]+$/.test(value)
const isDay = (value: unknown): value is number => Number.isInteger(value) && Number(value) >= 1 && Number(value) <= 7

function readEntries(saved: unknown): Entries {
  if (!isObject(saved)) return newEntries()
  const friends = (Array.isArray(saved.friends) ? saved.friends : []).filter(isObject).slice(0, MAX_FRIENDS).map(readFriend)
  // Each friend needs an id of their own
  const ids = new Set(friends.map((f) => f.id))
  if (ids.size < friends.length) friends.forEach((f, i) => { f.id = i + 1 })
  return {
    semester: saved.semester === 2 ? 2 : 1,
    friends: friends.length > 0 ? friends : newEntries().friends,
    apart: readList(saved.apart, isModuleCode),
  }
}

function readFriend(saved: Record<string, unknown>, index: number): Friend {
  const { id, name, skipLectures, setLunch, lunchHours, daysOff, strict } = saved
  const modules = readList(saved.modules, isModuleCode).slice(0, MAX_MODULES)
  const earliestStart = START_HOURS.find((hour) => hour === saved.earliestStart) ?? null
  const latestEnd = END_HOURS.find((hour) => hour === saved.latestEnd) ?? null
  const possible = earliestStart === null || latestEnd === null || earliestStart < latestEnd
  return {
    id: Number.isSafeInteger(id) && Number(id) > 0 ? Number(id) : index + 1,
    name: typeof name === 'string' ? name.slice(0, MAX_NAME_LENGTH) : `Friend ${index + 1}`,
    modules,
    skipLectures: readList(skipLectures, isModuleCode).filter((code) => modules.includes(code)),
    setLunch: setLunch === true,
    lunchHours: lunchHours === 2 ? 2 : 1,
    daysOff: readList(daysOff, isDay).sort(),
    earliestStart: possible ? earliestStart : null,
    latestEnd: possible ? latestEnd : null,
    strict: strict === true,
  }
}
