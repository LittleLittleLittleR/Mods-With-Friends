/** Turns a plan into blocks that can be drawn on a weekly grid. */
import type { CSSProperties } from 'react'

import type { Friend, Lesson, Plan } from './api'

export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const MODULE_COLORS = 10

export interface Block extends Lesson {
  moduleCode: string
  /** Everyone who attends, in the order of the friend cards */
  who: string[]
  /** Those who have this lecture but skip it, in the same order */
  absent: string[]
  /** Whether the friend whose timetable this is attends, or anyone when it is everyone's */
  going: boolean
  dayIndex: number
  /** Hours from midnight, for example 9.5 for 9:30 */
  start: number
  end: number
  /** Classes at overlapping times stand side by side: this one's position, out of how many */
  column: number
  columns: number
}

const toHours = (time: string) => Number(time.slice(0, 2)) + Number(time.slice(2)) / 60

export const formatHour = (hour: number) =>
  `${Math.floor(hour)}:${String(Math.round((hour % 1) * 60)).padStart(2, '0')}`

/** The blocks to draw for one friend, or for everyone when `viewer` is null. A shared class is one block. */
export function getBlocks(plan: Plan, viewer: string | null): Block[] {
  const everyone = plan.map((user) => user.username)
  const blocks = new Map<string, Block>()
  for (const user of plan) {
    if (viewer !== null && user.username !== viewer) continue
    for (const { moduleCode, lessons } of user.timetable) {
      for (const lesson of lessons) {
        const { classNo, lessonType, day, startTime, endTime, venue, weeks, attending, sharedWith, skippedBy } = lesson
        const key = JSON.stringify([moduleCode, lessonType, classNo, day, startTime, endTime, venue, weeks])
        blocks.set(key, {
          ...lesson,
          moduleCode,
          who: everyone.filter((name) => sharedWith.includes(name) || (attending && name === user.username)),
          absent: everyone.filter((name) => skippedBy.includes(name) || (!attending && name === user.username)),
          going: viewer === null ? attending || sharedWith.length > 0 : attending,
          dayIndex: DAYS.indexOf(day),
          start: toHours(startTime),
          end: toHours(endTime),
          column: 0,
          columns: 1,
        })
      }
    }
  }
  return placeSideBySide([...blocks.values()])
}

function placeSideBySide(blocks: Block[]): Block[] {
  const sorted = [...blocks].sort((a, b) => a.dayIndex - b.dayIndex || a.start - b.start || b.end - a.end)
  // A group is a run of blocks on one day with no gap between them. They share the day's width.
  let group: Block[] = []
  const finishGroup = () => {
    const columns = Math.max(0, ...group.map((b) => b.column + 1))
    group.forEach((b) => { b.columns = columns })
    group = []
  }
  for (const block of sorted) {
    if (!group.some((b) => b.dayIndex === block.dayIndex && b.end > block.start)) finishGroup()
    while (group.some((b) => b.column === block.column && b.end > block.start)) block.column++
    group.push(block)
  }
  finishGroup()
  return sorted
}

const average = (numbers: number[]) => numbers.reduce((sum, n) => sum + n, 0) / numbers.length

/** An average week for one friend, or per person when `viewer` is null, without skipped lectures. Null when there are no classes. */
export function getStats(blocks: Block[], viewer: string | null) {
  /** Start and end of each day that a person has classes */
  const days = new Map<string, { person: string; start: number; end: number }>()
  for (const { who, going, dayIndex, start, end } of blocks) {
    if (!going) continue
    for (const person of viewer === null ? who : [viewer]) {
      const key = `${dayIndex} ${person}`
      const day = days.get(key) ?? { person, start, end }
      days.set(key, { person, start: Math.min(day.start, start), end: Math.max(day.end, end) })
    }
  }
  if (days.size === 0) return null
  const all = [...days.values()]
  const people = new Set(all.map((day) => day.person)).size
  const toQuarter = (hour: number) => Math.round(hour * 4) / 4
  return {
    people,
    days: Math.round((all.length / people) * 10) / 10,
    start: toQuarter(average(all.map((day) => day.start))),
    end: toQuarter(average(all.map((day) => day.end))),
  }
}
export type Stats = NonNullable<ReturnType<typeof getStats>>

/** What an option can be good at. A lower score is better. */
const GOALS = [
  { best: 'Fewest days', better: 'Fewer days', score: (s: Stats) => s.days },
  { best: 'Latest starts', better: 'Later starts', score: (s: Stats) => -s.start },
  { best: 'Earliest finishes', better: 'Earlier finishes', score: (s: Stats) => s.end },
]

/** Why each option is worth a look. It compares the numbers that the page shows, so what it says is always visible. */
export function getReasons(options: (Stats | null)[]): (string | null)[] {
  // Only goals on which the options differ
  const goals = GOALS.map((goal) => ({ ...goal, scores: options.flatMap((s) => (s ? goal.score(s) : [])) }))
    .filter(({ scores }) => new Set(scores).size > 1)
  const first = options[0]
  return options.map((stats, i) => {
    if (!stats || !first || goals.length === 0) return null
    const best = goals.filter(({ score, scores }) => score(stats) === Math.min(...scores)).map((goal) => goal.best)
    if (best.length > 0) return [best[0], ...best.slice(1).map((text) => text.toLowerCase())].join(', ')
    if (i === 0) return 'First match'
    const better = goals.find(({ score }) => score(stats) < score(first))
    return better ? `${better.better} than option 1` : 'Another way to fit'
  })
}

/** The days and hours the grid must show: at least Monday to Friday, 8:00 to 18:00. */
export function getRange(blocks: Block[]) {
  return {
    days: Math.max(5, ...blocks.map((b) => b.dayIndex + 1)),
    from: Math.min(8, ...blocks.map((b) => Math.floor(b.start))),
    to: Math.max(18, ...blocks.map((b) => Math.ceil(b.end))),
  }
}
export type Range = ReturnType<typeof getRange>

/** Where a block goes on the grid, in percent */
export function getPosition(block: Block, { days, from, to }: Range): CSSProperties {
  const width = 100 / days
  return {
    left: `${block.dayIndex * width + (block.column * width) / block.columns}%`,
    width: `${width / block.columns}%`,
    top: `${((block.start - from) / (to - from)) * 100}%`,
    height: `${((block.end - block.start) / (to - from)) * 100}%`,
  }
}

/** Gives each module one of the theme's module colours. They only repeat when there are more modules than colours. */
export function assignColors(codes: string[]): Map<string, number> {
  const colors = new Map<string, number>()
  const uses: number[] = Array(MODULE_COLORS).fill(0)
  for (const code of [...new Set(codes)].sort()) {
    let color = [...code].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 9973, 0) % MODULE_COLORS
    // Start from a colour that depends on the code, so that it rarely changes, and move on to the next least used one
    const leastUsed = Math.min(...uses)
    while (uses[color] > leastUsed) color = (color + 1) % MODULE_COLORS
    uses[color]++
    colors.set(code, color)
  }
  return colors
}

/** Style for an element that uses the classes bg-module-soft, border-module-mid or text-module-ink. */
export function moduleColor(color = 0): CSSProperties {
  return Object.fromEntries(
    ['soft', 'mid', 'ink'].map((tone) => [`--module-${tone}`, `var(--module-${color}-${tone})`]),
  )
}

/** One letter for each friend, with a number when two friends have the same letter */
export function getInitials(names: string[]): string[] {
  const letters = names.map((name) => ([...name.trim()][0] ?? '?').toUpperCase())
  return letters.map((letter, i) =>
    letters.filter((l) => l === letter).length === 1
      ? letter
      : letter + letters.slice(0, i + 1).filter((l) => l === letter).length,
  )
}

/** Modules that at least two friends take, with the friends who take them */
export function getCommonModules(friends: Friend[]) {
  const codes = [...new Set(friends.flatMap((f) => f.modules))]
  return codes
    .map((code) => ({ code, friends: friends.filter((f) => f.modules.includes(code)) }))
    .filter((module) => module.friends.length > 1)
}
