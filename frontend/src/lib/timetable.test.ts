import { expect, test } from 'vitest'

import type { Plan } from './api'
import { assignColors, getBlocks, getInitials, getRange, getReasons, getStats } from './timetable'

const plan = (...times: [string, string, string][]): Plan => [{
  username: 'Ana', nusmods_link: null, notes: [],
  timetable: [{
    moduleCode: 'CS2100', title: '',
    lessons: times.map(([day, startTime, endTime], i) => ({
      classNo: String(i), day, startTime, endTime, weeks: [1], lessonType: 'Lab', venue: '', attending: true, sharedWith: [], skippedBy: [],
    })),
  }],
}]
const columns = (p: Plan) => getBlocks(p, null).map((b) => [b.classNo, b.column, b.columns])

test('puts overlapping classes side by side', () => {
  expect(columns(plan(['Monday', '0900', '1100'], ['Monday', '1000', '1200'], ['Monday', '1100', '1300'])))
    .toEqual([['0', 0, 2], ['1', 1, 2], ['2', 0, 2]])
})

test('classes that only touch, or are on other days, keep the full width', () => {
  expect(columns(plan(['Monday', '0900', '1000'], ['Monday', '1000', '1100'], ['Tuesday', '0900', '1000'])))
    .toEqual([['0', 0, 1], ['1', 0, 1], ['2', 0, 1]])
})

test('the grid grows for early, late and Saturday classes', () => {
  expect(getRange([])).toEqual({ days: 5, from: 8, to: 18 })
  expect(getRange(getBlocks(plan(['Saturday', '0730', '2130']), null))).toEqual({ days: 6, from: 7, to: 22 })
})

test('modules get different colours until all 10 are used, then repeat evenly', () => {
  const codes = Array.from({ length: 10 }, (_, i) => `CS${1000 + i * 37}`)
  expect(new Set(assignColors(codes).values()).size).toBe(10)
  const twenty = [...assignColors([...codes, ...codes.map((c) => c + 'X')]).values()]
  expect(new Set(twenty).size).toBe(10)
  expect(twenty.every((color) => twenty.filter((c) => c === color).length === 2)).toBe(true)
})

test('friends with the same first letter get a number', () => {
  expect(getInitials(['Ana', 'Ben', 'adam', ''])).toEqual(['A1', 'B', 'A2', '?'])
})

test('says what each option is best at, from the numbers shown', () => {
  const stats = (days: number, start: number, end: number) => ({ people: 1, days, start, end })
  expect(getReasons([stats(5, 9, 17), stats(4, 9, 18), stats(5, 11, 18), stats(5, 10, 18)]))
    .toEqual(['Earliest finishes', 'Fewest days', 'Latest starts', 'Later starts than option 1'])
  expect(getReasons([stats(5, 10, 17), stats(4, 9, 16), stats(4, 11, 16), stats(5, 9, 18)]))
    .toEqual(['First match', 'Fewest days, earliest finishes', 'Fewest days, latest starts, earliest finishes', 'Another way to fit'])
  expect(getReasons([stats(4, 9, 17), null, stats(4, 9, 17)])).toEqual([null, null, null])
})

test('averages the days of everyone who attends', () => {
  const blocks = getBlocks(plan(['Monday', '0900', '1100'], ['Monday', '1400', '1600'], ['Friday', '1200', '1300']), null)
  blocks[2].who.push('Ben') // Ben only comes on Friday
  expect(getStats(blocks, 'Ana')).toEqual({ people: 1, days: 2, start: 10.5, end: 14.5 })
  expect(getStats(blocks, null)).toEqual({ people: 2, days: 1.5, start: 11, end: 14 })
  expect(getStats([], null)).toBeNull()
})
