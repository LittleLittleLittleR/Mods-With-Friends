/** Turns a plan into blocks that can be drawn on a weekly grid. */
import type { CSSProperties } from 'react'

import type { Friend, Lesson, Plan } from './api'

export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const MODULE_COLORS = 10

export interface Block extends Lesson {
  moduleCode: string
  /** Everyone who attends, in the order of the friend cards */
  who: string[]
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
        const { classNo, lessonType, day, startTime, endTime, venue, weeks, sharedWith } = lesson
        const key = JSON.stringify([moduleCode, lessonType, classNo, day, startTime, endTime, venue, weeks])
        blocks.set(key, {
          ...lesson,
          moduleCode,
          who: everyone.filter((name) => name === user.username || sharedWith.includes(name)),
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
