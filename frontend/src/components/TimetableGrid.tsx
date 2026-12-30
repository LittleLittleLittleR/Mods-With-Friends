import { cn } from '@/lib/utils'
import { DAYS, formatHour, getPosition, moduleColor, type Block, type Range } from '@/lib/timetable'

const HOUR_HEIGHT = 60 // pixels, enough for the three lines of a one-hour class
const MAX_BADGES = 3

interface Props {
  blocks: Block[]
  range: Range
  colors: Map<string, number>
  /** Friend's name to the letter shown on blocks */
  initials: Map<string, string>
}

/** The weekly timetable. Filled blocks are classes with friends, dashed ones are attended alone, faint ones are skipped. */
export function TimetableGrid({ blocks, range, colors, initials }: Props) {
  const days = DAYS.slice(0, range.days)
  const hours = Array.from({ length: range.to - range.from }, (_, i) => range.from + i)
  // Wide enough to read classes that stand side by side. Small screens scroll sideways.
  const dayWidth = Math.max(160, ...blocks.map((b) => b.columns * 100))
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Weekly timetable">
      <div style={{ minWidth: 52 + days.length * dayWidth }}>
        <div className="ml-13 flex pb-2 font-semibold">
          {days.map((day) => <span key={day} className="flex-1 text-center">{day.slice(0, 3)}</span>)}
        </div>
        <div className="relative" style={{ height: hours.length * HOUR_HEIGHT }}>
          {hours.map((hour, i) => (
            <div key={hour} style={{ top: i * HOUR_HEIGHT }} className="absolute inset-x-0 border-t pt-0.5 text-xs text-muted-foreground">
              {formatHour(hour)}
            </div>
          ))}
          <div className="absolute inset-y-0 right-0 left-13">
            {days.map((day, i) => (
              <div key={day} style={{ left: `${(i * 100) / days.length}%` }} className="absolute inset-y-0 border-l" />
            ))}
            <ul>
              {blocks.map((block, i) => <GridBlock key={i} {...{ block, range, colors, initials }} />)}
            </ul>
          </div>
        </div>
      </div>
    </div>
  )
}

function GridBlock({ block, range, colors, initials }: Omit<Props, 'blocks'> & { block: Block }) {
  const { going } = block
  const shared = going && block.who.length > 1
  const hours = block.end - block.start
  const lesson = `${block.lessonType} ${block.classNo}`
  const time = `${formatHour(block.start)} to ${formatHour(block.end)}`
  const weeks = Array.isArray(block.weeks) ? `weeks ${block.weeks.join(', ')}` : ''
  const details = [`${block.moduleCode} ${lesson}`, `${block.day} ${time}`, block.venue, weeks, block.who.join(', '), block.absent.length > 0 && `Not going: ${block.absent.join(', ')}`]
    .filter(Boolean).join('\n')
  // Side by side, the badges can take a line of their own, which leaves no room for the venue in a short class
  const showVenue = hours >= (block.columns > 1 ? 1.5 : 1)
  const people = [...block.who.map((name) => ({ name, goes: true })), ...block.absent.map((name) => ({ name, goes: false }))]
  const badges = people.slice(0, people.length > MAX_BADGES ? MAX_BADGES - 1 : MAX_BADGES)
    .map(({ name, goes }) => ({ text: initials.get(name), goes }))
  if (people.length > MAX_BADGES) badges.push({ text: `+${people.length - badges.length}`, goes: true })

  return (
    <li style={getPosition(block, range)} className="absolute px-0.5 py-px">
      <div
        title={details}
        style={moduleColor(colors.get(block.moduleCode))}
        className={cn(
          'h-full overflow-hidden rounded-lg border border-module-mid px-1.5 py-1 text-xs leading-tight',
          shared ? 'border-l-4 bg-module-soft' : 'border-dashed bg-card',
          !going && 'opacity-60',
        )}
      >
        <span className="sr-only">{details}</span>
        <div aria-hidden>
          <div className="flex flex-wrap items-start justify-between gap-x-1">
            <strong className="text-[13px] text-module-ink">{block.moduleCode}</strong>
            <span className="flex gap-0.5">
              {badges.map(({ text, goes }) => (
                <span
                  key={text}
                  className={cn(
                    'grid h-4.5 min-w-4.5 place-items-center rounded-full px-0.5 text-[11px] font-bold',
                    goes ? 'bg-module-ink text-card' : 'border border-dashed border-module-mid text-module-ink line-through',
                  )}
                >
                  {text}
                </span>
              ))}
            </span>
          </div>
          {hours >= 0.75 && <div className="truncate">{going || showVenue ? lesson : 'Not going'}</div>}
          {showVenue && <div className="truncate">{going ? block.venue : 'Not going'}</div>}
        </div>
      </div>
    </li>
  )
}
