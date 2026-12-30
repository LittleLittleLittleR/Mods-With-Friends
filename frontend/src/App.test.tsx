import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import App from './App'

const MODULES = [
  { moduleCode: 'CS2100', title: 'Computer Organisation', semesters: [1, 2] },
  { moduleCode: 'CS2030S', title: 'Programming Methodology II', semesters: [2] },
  { moduleCode: 'CP3200', title: 'Internship', semesters: [3, 4] },
]

const lesson = (classNo: string, day: string, sharedWith: string[]) => ({
  classNo, day, sharedWith, attending: true, skippedBy: [] as string[], startTime: '1000', endTime: '1200', weeks: [1, 2, 3], lessonType: 'Lecture', venue: 'LT19',
})
const user = (username: string, lessons: object[], notes: string[] = []) => ({
  username, notes, nusmods_link: `https://nusmods.com/${username}`,
  timetable: [{ moduleCode: 'CS2100', title: 'Computer Organisation', lessons }],
})
const PLANS = [
  [user('Friend 1', [lesson('1', 'Monday', ['Friend 2'])]), user('Friend 2', [lesson('1', 'Monday', ['Friend 1'])])],
  [user('Friend 1', [lesson('2', 'Tuesday', [])], ['CS2100: something to know.']), user('Friend 2', [])],
]

const NO_LIMITS = {
  skip_lectures: [], set_lunch: false, lunch_hours: 1, days_without_class: [], earliest_start: null, latest_end: null, strict_limits: false,
}

const planner = vi.fn()

beforeEach(() => {
  planner.mockResolvedValue(new Response(JSON.stringify(PLANS)))
  vi.stubGlobal('fetch', (url: string, options: RequestInit) =>
    url.includes('moduleList') ? Promise.resolve(new Response(JSON.stringify(MODULES))) : planner(url, options))
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.clear()
  planner.mockReset()
})

const friendCard = (name: string) => within(screen.getByRole('group', { name }))

async function addModule(name: string, code: string) {
  await userEvent.click(friendCard(name).getByRole('button', { name: 'Add' }))
  await userEvent.type(friendCard(name).getByLabelText('Search modules'), code.toLowerCase())
  await userEvent.click(await friendCard(name).findByRole('button', { name: new RegExp(`^${code}`) }))
  await userEvent.click(friendCard(name).getByRole('button', { name: 'Done' }))
}

test('plans for two friends and shows who shares each class', async () => {
  render(<App />)
  expect(screen.getByRole('button', { name: 'Find timetables' })).toBeDisabled()
  await addModule('Friend 1', 'CS2100')
  await addModule('Friend 2', 'CS2100')
  await userEvent.click(friendCard('Friend 1').getByRole('switch', { name: 'Set Lunch' }))
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))

  const grid = within(await screen.findByRole('region', { name: 'Weekly timetable' }))
  // One block for the class they share, not one each
  expect(grid.getByRole('listitem')).toHaveTextContent('CS2100 Lecture 1 Monday 10:00 to 12:00')
  expect(grid.getByRole('listitem')).toHaveTextContent('Friend 1, Friend 2')
  expect(planner.mock.calls[0][0]).toBe('/api/timetables/options')
  expect(JSON.parse(planner.mock.calls[0][1].body)).toEqual({
    semester: 1,
    users: ['Friend 1', 'Friend 2'],
    'Friend 1': { ...NO_LIMITS, modules: ['CS2100'], set_lunch: true },
    'Friend 2': { ...NO_LIMITS, modules: ['CS2100'] },
    shared: { CS2100: [['Friend 1', 'Friend 2']] },
  })
})

test('compares options and shows one friend at a time', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  await userEvent.click(await screen.findByRole('button', { name: /^Option 2/ }))
  expect(screen.getByRole('region', { name: 'Weekly timetable' })).toHaveTextContent('Tuesday')
  expect(screen.getByText(/something to know/)).toBeVisible()
  await userEvent.click(screen.getByRole('radio', { name: 'Friend 2' }))
  expect(screen.queryByText(/something to know/)).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Open in NUSMods' })).toHaveAttribute('href', 'https://nusmods.com/Friend 2')
})

test('lectures can be skipped for one module', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  const lectures = () => friendCard('Friend 1').getByRole('switch', { name: 'Friend 1 goes to CS2100 lectures' })
  expect(lectures()).toBeChecked()
  await userEvent.click(lectures())
  expect(lectures()).not.toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  expect(JSON.parse(planner.mock.calls[0][1].body)['Friend 1'].skip_lectures).toEqual(['CS2100'])
  // Removing the module forgets the choice
  await userEvent.click(friendCard('Friend 1').getByRole('button', { name: 'Remove CS2100 for Friend 1' }))
  await addModule('Friend 1', 'CS2100')
  expect(lectures()).toBeChecked()
})

test('a skipped lecture stays in the timetable, marked as not going', async () => {
  planner.mockResolvedValue(new Response(JSON.stringify([[
    user('Friend 1', [{ ...lesson('1', 'Monday', ['Friend 2']), attending: false }]),
    user('Friend 2', [{ ...lesson('1', 'Monday', []), skippedBy: ['Friend 1'] }]),
  ]])))
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  const block = async () => within(await screen.findByRole('region', { name: 'Weekly timetable' })).getByRole('listitem')
  // One block for both, which says who goes
  expect(await block()).toHaveTextContent(/Friend 2\s*Not going: Friend 1/)
  await userEvent.click(screen.getByRole('radio', { name: 'Friend 1' }))
  expect(within(await block()).getByText('Not going')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Option 1/ })).toHaveTextContent('No classes')
  await userEvent.click(screen.getByRole('radio', { name: 'Friend 2' }))
  expect(within(await block()).queryByText('Not going')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Option 1/ })).toHaveTextContent('1 day')
})

test('a module that friends turn off is not shared', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  await addModule('Friend 2', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'CS2100 Friend 1, Friend 2' }))
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  expect(JSON.parse(planner.mock.calls[0][1].body).shared).toEqual({})
})

test('only finds modules of the chosen semester', async () => {
  render(<App />)
  await userEvent.click(friendCard('Friend 1').getByRole('button', { name: 'Add' }))
  await userEvent.type(screen.getByLabelText('Search modules'), 'cs2030s')
  expect(await screen.findByText('No match in semester 1')).toBeVisible()
  await userEvent.click(screen.getByRole('radio', { name: 'Sem 2' }))
  expect(screen.getByRole('button', { name: /^CS2030S/ })).toBeVisible()
})

test('says when a module is in the other semester and switches to it', async () => {
  render(<App />)
  await userEvent.click(friendCard('Friend 1').getByRole('button', { name: 'Add' }))
  const search = screen.getByLabelText('Search modules')
  await userEvent.type(search, 'cs2030s')
  expect(await screen.findByText('In semester 2: CS2030S')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Switch to Sem 2' }))
  expect(screen.getByRole('radio', { name: 'Sem 2' })).toBeChecked()
  expect(search).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(friendCard('Friend 1').getByRole('button', { name: 'Remove CS2030S for Friend 1' })).toBeVisible()
})

test('says when a module is only in special term, or nowhere', async () => {
  render(<App />)
  await userEvent.click(friendCard('Friend 1').getByRole('button', { name: 'Add' }))
  const search = screen.getByLabelText('Search modules')
  await userEvent.type(search, 'cp3200')
  expect(await screen.findByText('Only in special term, which is not covered here: CP3200')).toBeVisible()
  await userEvent.clear(search)
  await userEvent.type(search, 'zz9999')
  expect(screen.getByText('No match in semester 1')).toBeVisible()
  expect(screen.queryByText(/special term|In semester/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Switch to Sem/ })).not.toBeInTheDocument()
})

test('shows why planning failed and says when results are outdated', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  await screen.findByRole('region', { name: 'Weekly timetable' })
  await userEvent.type(friendCard('Friend 1').getByLabelText('Name'), 'x')
  expect(screen.getByText(/You made changes/)).toBeVisible()

  planner.mockResolvedValue(new Response(JSON.stringify({ detail: 'Could not reach NUSMods.' }), { status: 502 }))
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach NUSMods.')
})

test('asks for different names', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  const name = friendCard('Friend 2').getByLabelText('Name')
  await userEvent.clear(name)
  expect(screen.getByText('Give every friend a name')).toBeVisible()
  await userEvent.type(name, 'Friend 1')
  expect(screen.getByText('Give each friend a different name')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Find timetables' })).toBeDisabled()
})

test('keeps the keyboard focus while adding modules', async () => {
  render(<App />)
  await userEvent.click(friendCard('Friend 1').getByRole('button', { name: 'Add' }))
  await userEvent.type(screen.getByLabelText('Search modules'), 'cs 2100') // the space is ignored
  await userEvent.click(await screen.findByRole('button', { name: /^CS2100/ }))
  expect(screen.getByLabelText('Search modules')).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(friendCard('Friend 1').getByRole('button', { name: 'Add' })).toHaveFocus()
})

test('switches the theme and remembers it', async () => {
  document.documentElement.classList.add('dark')
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }))
  expect(document.documentElement).not.toHaveClass('dark')
  expect(localStorage.getItem('theme')).toBe('light')
  await userEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
  expect(document.documentElement).toHaveClass('dark')
  expect(localStorage.getItem('theme')).toBe('dark')
})

test('sends the class days and hours a friend chooses, as a preference or a rule', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  const card = friendCard('Friend 1')
  expect(card.queryByRole('radio', { name: 'Must' })).not.toBeInTheDocument()
  await userEvent.click(card.getByRole('button', { name: 'Friday' }))
  await userEvent.selectOptions(card.getByLabelText('Start from'), 'From 14:00')
  await userEvent.selectOptions(card.getByLabelText('End by'), 'Until 18:00')
  // An end before the start cannot be chosen
  expect(within(card.getByLabelText('End by')).queryByRole('option', { name: 'Until 14:00' })).not.toBeInTheDocument()
  await userEvent.click(card.getByRole('radio', { name: 'Must' }))
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  const body = JSON.parse(planner.mock.calls[0][1].body)
  expect(body['Friend 1']).toMatchObject({
    days_without_class: [5], earliest_start: 840, latest_end: 1080, strict_limits: true,
  })
  expect(body['Friend 2']).toMatchObject(NO_LIMITS)
})

test('asks for at least one class day', async () => {
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  for (const day of within(friendCard('Friend 2').getByRole('group', { name: 'Class days' })).getAllByRole('button')) {
    await userEvent.click(day)
  }
  expect(screen.getByText('Choose a class day for Friend 2')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Find timetables' })).toBeDisabled()
})

test('keeps what was entered after a refresh', async () => {
  const page = render(<App />)
  await userEvent.click(screen.getByRole('radio', { name: 'Sem 2' }))
  await addModule('Friend 1', 'CS2100')
  await userEvent.click(friendCard('Friend 1').getByRole('switch', { name: 'Friend 1 goes to CS2100 lectures' }))
  await addModule('Friend 2', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'CS2100 Friend 1, Friend 2' }))
  const card = friendCard('Friend 1')
  await userEvent.click(card.getByRole('switch', { name: 'Set Lunch' }))
  await userEvent.click(card.getByRole('button', { name: /^Lunch lasts 1 h/ }))
  await userEvent.click(card.getByRole('button', { name: 'Friday' }))
  await userEvent.selectOptions(card.getByLabelText('Start from'), 'From 14:00')
  await userEvent.selectOptions(card.getByLabelText('End by'), 'Until 18:00')
  await userEvent.click(card.getByRole('radio', { name: 'Must' }))
  await userEvent.clear(card.getByLabelText('Name'))
  await userEvent.type(screen.getAllByLabelText('Name')[0], 'Ann')
  await userEvent.click(screen.getByRole('button', { name: 'Add friend' }))

  page.unmount()
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  expect(JSON.parse(planner.mock.calls[0][1].body)).toEqual({
    semester: 2,
    users: ['Ann', 'Friend 2', 'Friend 3'],
    Ann: {
      skip_lectures: ['CS2100'], modules: ['CS2100'], set_lunch: true, lunch_hours: 2,
      days_without_class: [5], earliest_start: 840, latest_end: 1080, strict_limits: true,
    },
    'Friend 2': { ...NO_LIMITS, modules: ['CS2100'] },
    'Friend 3': { ...NO_LIMITS, modules: [] },
    shared: {},
  })
})

test('clears everything, but only after asking', async () => {
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
  const page = render(<App />)
  expect(screen.queryByRole('button', { name: 'Clear all' })).not.toBeInTheDocument()
  await addModule('Friend 1', 'CS2100')
  await userEvent.click(screen.getByRole('button', { name: 'Find timetables' }))
  await screen.findByRole('region', { name: 'Weekly timetable' })
  await userEvent.click(screen.getByRole('button', { name: 'Clear all' }))
  expect(friendCard('Friend 1').getByText('CS2100')).toBeVisible()

  confirm.mockReturnValue(true)
  await userEvent.click(screen.getByRole('button', { name: 'Clear all' }))
  expect(screen.queryByText('CS2100')).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Weekly timetable' })).not.toBeInTheDocument()
  expect(localStorage.getItem('entries')).toBeNull()
  page.unmount()
  render(<App />)
  expect(screen.queryByText('CS2100')).not.toBeInTheDocument()
})

test('still works when the browser blocks storage', async () => {
  vi.stubGlobal('localStorage', {
    getItem: () => { throw new Error('blocked') },
    setItem: () => { throw new Error('blocked') },
    removeItem: () => { throw new Error('blocked') },
    clear: () => {},
  })
  render(<App />)
  await addModule('Friend 1', 'CS2100')
  expect(friendCard('Friend 1').getByText('CS2100')).toBeVisible()
})
