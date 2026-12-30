import { ExternalLink, LoaderCircle, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'

import { FriendCard } from '@/components/FriendCard'
import { OptionCard } from '@/components/OptionCard'
import { ThemeToggle } from '@/components/ThemeToggle'
import { TimetableGrid } from '@/components/TimetableGrid'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { buildRequest, findPlans, type Friend, type Plan } from '@/lib/api'
import { isUntouched, loadEntries, MAX_FRIENDS, newEntries, newFriend, saveEntries, type Entries } from '@/lib/entries'
import { assignColors, DAYS, getBlocks, getCommonModules, getInitials, getRange, getReasons, getStats, moduleColor } from '@/lib/timetable'
import { cn } from '@/lib/utils'

/** What stops us from planning, or null */
function findProblem(friends: Friend[]): string | null {
  const names = friends.map((f) => f.name.trim())
  if (names.includes('')) return 'Give every friend a name'
  if (new Set(names).size < names.length) return 'Give each friend a different name'
  if (friends.every((f) => f.modules.length === 0)) return 'Add some modules first'
  const noDays = friends.find((f) => f.daysOff.length === DAYS.length)
  if (noDays) return `Choose a class day for ${noDays.name.trim()}`
  return null
}

export default function App() {
  const [start, setStart] = useState(() => ({ round: 0, entries: loadEntries() }))

  function clear() {
    if (!window.confirm('Clear all friends and their modules?')) return
    setStart({ round: start.round + 1, entries: newEntries() })
  }

  // A new key makes React build the page afresh, so nothing of the old entries or timetables stays behind
  return <Planner key={start.round} start={start.entries} onClear={clear} />
}

function Planner({ start, onClear }: { start: Entries; onClear: () => void }) {
  const [semester, setSemester] = useState(start.semester)
  const [friends, setFriends] = useState(start.friends)
  const [apart, setApart] = useState(start.apart)
  /** The plans, and the request they answer */
  const [result, setResult] = useState<{ plans: Plan[]; request: string } | null>(null)
  const [selected, setSelected] = useState(0)
  /** Whose timetable is showing: a position in the plan, or null for everyone */
  const [viewer, setViewer] = useState<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const entries = { semester, friends, apart }
  useEffect(() => saveEntries({ semester, friends, apart }), [semester, friends, apart])

  const common = getCommonModules(friends)
  const request = buildRequest(semester, friends, common.map((m) => m.code).filter((code) => !apart.includes(code)))
  const problem = findProblem(friends)
  const outdated = result !== null && result.request !== JSON.stringify(request)

  const plans = result?.plans ?? []
  const plan = plans[selected]
  const names = plan?.map((user) => user.username) ?? []
  const person = viewer === null ? null : plan?.[viewer]
  const options = plans.map((p) => getBlocks(p, person?.username ?? null))
  const stats = options.map((blocks) => getStats(blocks, person?.username ?? null))
  const reasons = getReasons(stats)
  const range = getRange(options.flat())
  const initials = getInitials(friends.map((f) => f.name))
  const colors = assignColors([
    ...friends.flatMap((f) => f.modules),
    ...plans.flatMap((p) => p.flatMap((user) => user.timetable.map((m) => m.moduleCode))),
  ])
  const notes = (person ? [person] : plan ?? []).filter((user) => user.notes.length > 0)

  const changeFriend = (id: number, changes: Partial<Friend>) =>
    setFriends((all) => all.map((f) => (f.id === id ? { ...f, ...changes } : f)))

  async function search() {
    setLoading(true)
    setError(null)
    try {
      setResult({ plans: await findPlans(request), request: JSON.stringify(request) })
      setSelected(0)
      setViewer(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-3 sm:px-6">
          <h1 className="text-base font-bold sm:text-xl">Mods With Friends</h1>
          <div className="-mr-2 flex items-center gap-2 sm:mr-0">
            <ToggleGroup
              type="single"
              aria-label="Semester"
              value={String(semester)}
              onValueChange={(value: string) => value && setSemester(Number(value))}
            >
              <ToggleGroupItem value="1" className="px-2.5 sm:px-3.5">Sem 1</ToggleGroupItem>
              <ToggleGroupItem value="2" className="px-2.5 sm:px-3.5">Sem 2</ToggleGroupItem>
            </ToggleGroup>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-6 sm:px-6">
        <section aria-label="Friends" className="grid grid-cols-[repeat(auto-fill,minmax(min(280px,100%),1fr))] items-start gap-4">
          {friends.map((friend, i) => (
            <FriendCard
              key={friend.id}
              friend={friend}
              initial={initials[i]}
              semester={semester}
              colors={colors}
              onChange={(changes) => changeFriend(friend.id, changes)}
              onSemesterChange={setSemester}
              onRemove={friends.length > 1 ? () => setFriends(friends.filter((f) => f !== friend)) : undefined}
            />
          ))}
          {friends.length < MAX_FRIENDS && (
            <Button
              variant="outline"
              className="h-14 rounded-xl border-dashed border-input bg-transparent text-primary"
              onClick={() => setFriends([...friends, newFriend(Math.max(...friends.map((f) => f.id)) + 1)])}
            >
              <Plus /> Add friend
            </Button>
          )}
        </section>

        <section aria-label="Plan" className="flex flex-wrap items-center gap-2.5">
          {common.length > 0 && <strong>Take together</strong>}
          {common.map((module) => {
            const on = !apart.includes(module.code)
            return (
              <button
                key={module.code}
                type="button"
                aria-pressed={on}
                style={moduleColor(colors.get(module.code))}
                onClick={() => setApart(on ? [...apart, module.code] : apart.filter((code) => code !== module.code))}
                className={cn(
                  'min-h-9 max-w-full rounded-full border px-3 text-left wrap-anywhere outline-none focus-visible:ring-[3px] focus-visible:ring-ring',
                  on ? 'border-module-mid bg-module-soft text-module-ink' : 'bg-card text-muted-foreground line-through',
                )}
              >
                <b className="font-semibold">{module.code}</b> {module.friends.map((f) => f.name.trim()).join(', ')}
              </button>
            )
          })}
          <div className="ml-auto flex items-center gap-3">
            <span className="text-muted-foreground">{problem ?? (outdated && 'You made changes. Search again.')}</span>
            {!isUntouched(entries) && <Button variant="ghost" size="lg" onClick={onClear}>Clear all</Button>}
            <Button size="lg" disabled={loading || problem !== null} onClick={search}>
              {loading && <LoaderCircle className="animate-spin" />}
              Find timetables
            </Button>
          </div>
        </section>

        {error && (
          <p role="alert" className="rounded-lg border border-destructive bg-card px-4 py-3 text-destructive">{error}</p>
        )}

        {plan && (
          <div className={cn('flex flex-col gap-5 transition-opacity', loading && 'opacity-60')}>
            <section aria-label="Options" className="grid grid-cols-[repeat(auto-fit,minmax(min(230px,calc(50%-0.5rem)),1fr))] gap-4">
              {options.map((blocks, i) => (
                <OptionCard
                  key={i}
                  name={`Option ${i + 1}`}
                  blocks={blocks}
                  stats={stats[i]}
                  reason={reasons[i]}
                  range={range}
                  colors={colors}
                  selected={i === selected}
                  onSelect={() => setSelected(i)}
                />
              ))}
            </section>

            <Card>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <ToggleGroup
                  type="single"
                  aria-label="Whose timetable"
                  value={String(viewer ?? 'all')}
                  onValueChange={(value: string) => value && setViewer(value === 'all' ? null : Number(value))}
                >
                  <ToggleGroupItem value="all">Everyone</ToggleGroupItem>
                  {names.map((name, i) => <ToggleGroupItem key={name} value={String(i)}>{name}</ToggleGroupItem>)}
                </ToggleGroup>
                <div className="flex flex-wrap items-center gap-4 text-muted-foreground">
                  <span className="flex items-center gap-1.5">
                    <span className="h-3.5 w-4.5 rounded-sm border border-l-4 border-primary bg-secondary" /> With friends
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3.5 w-4.5 rounded-sm border border-dashed border-primary" /> Alone
                  </span>
                  {options[selected].some((block) => block.absent.length > 0) && (
                    <span className="flex items-center gap-1.5">
                      <span className="grid size-4.5 place-items-center rounded-full border border-dashed border-primary text-[11px] font-bold line-through">A</span> Not going
                    </span>
                  )}
                  {person?.nusmods_link && (
                    <Button asChild variant="link" className="px-0">
                      <a href={person.nusmods_link} target="_blank" rel="noreferrer">Open in NUSMods <ExternalLink /></a>
                    </Button>
                  )}
                </div>
              </div>

              {notes.length > 0 && (
                <ul aria-label="Notes" className="rounded-lg bg-muted px-4 py-3">
                  {notes.flatMap((user) => user.notes.map((note) => (
                    <li key={user.username + note}><b className="font-semibold">{user.username}:</b> {note}</li>
                  )))}
                </ul>
              )}

              <TimetableGrid
                blocks={options[selected]}
                range={range}
                colors={colors}
                initials={new Map(names.map((name, i) => [name, getInitials(names)[i]]))}
              />
            </Card>
          </div>
        )}
      </main>
    </>
  )
}
