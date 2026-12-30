import { afterEach, expect, test } from 'vitest'

import { loadEntries, newEntries, newFriend, saveEntries } from './entries'

afterEach(() => localStorage.clear())

const load = (saved: unknown) => {
  localStorage.setItem('entries', JSON.stringify(saved))
  return loadEntries()
}

test('starts afresh when nothing usable is saved', () => {
  expect(loadEntries()).toEqual(newEntries())
  localStorage.setItem('entries', '{"semester": 2, "frie')
  expect(loadEntries()).toEqual(newEntries())
  for (const saved of [null, 5, 'text', [], {}, { friends: null }, { friends: [] }, { friends: [null, 3, []] }]) {
    expect(load(saved)).toEqual(newEntries())
  }
})

test('keeps the good values and replaces only the broken ones', () => {
  const broken = {
    id: 'x', name: 5, modules: ['CS2100', 7, null, 'CS2100', 'not a code'], skipLectures: ['CS2100', 'MA1521', 4], setLunch: 'yes', lunchHours: 9,
    daysOff: [6, 0, 5, 8, '1'], earliestStart: 18, latestEnd: 12, strict: 1,
  }
  const old = { id: 7, name: 'Ann', modules: ['MA1521'] } // from before a setting was added
  expect(load({ semester: 9, friends: [broken, old], apart: ['CS2100', {}] })).toEqual({
    semester: 1,
    friends: [
      { ...newFriend(1), modules: ['CS2100'], skipLectures: ['CS2100'], daysOff: [5, 6] },
      { ...newFriend(7), name: 'Ann', modules: ['MA1521'] },
    ],
    apart: ['CS2100'],
  })
})

test('keeps to the limits, and gives each friend an id of their own', () => {
  const friend = { ...newFriend(3), modules: Array.from({ length: 40 }, (_, i) => `CS${i}`) }
  const { friends } = load({ friends: Array(30).fill(friend) })
  expect(friends.map((f) => f.id)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
  expect(friends[0].modules).toHaveLength(15)
})

test('stores nothing until something is entered', () => {
  saveEntries({ ...newEntries(), semester: 2 })
  expect(loadEntries().semester).toBe(2)
  saveEntries(newEntries())
  expect(localStorage).toHaveLength(0)
})
