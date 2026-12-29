import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import type { Friend } from '@/lib/api'
import { DAYS, formatHour } from '@/lib/timetable'
import { cn } from '@/lib/utils'

const START_HOURS = [9, 10, 11, 12, 13, 14, 15, 16, 17, 18]
const END_HOURS = [12, 13, 14, 15, 16, 17, 18, 19, 20, 21]

interface Props {
  friend: Friend
  onChange: (changes: Partial<Friend>) => void
}

/** The days and hours in which a friend wants classes, and whether that is a preference or a rule */
export function ClassTimes({ friend, onChange }: Props) {
  const { daysOff, earliestStart, latestEnd, strict } = friend
  return (
    <>
      <div role="group" aria-label="Class days" className="flex gap-1">
        {DAYS.map((day, i) => {
          const on = !daysOff.includes(i + 1)
          return (
            <button
              key={day}
              type="button"
              aria-label={day}
              aria-pressed={on}
              onClick={() => onChange({ daysOff: on ? [...daysOff, i + 1].sort() : daysOff.filter((d) => d !== i + 1) })}
              className={cn(
                'h-8 min-w-0 flex-1 rounded-md border font-medium outline-none focus-visible:ring-[3px] focus-visible:ring-ring',
                on ? 'border-transparent bg-secondary text-secondary-foreground' : 'border-dashed border-input text-muted-foreground line-through',
              )}
            >
              {day.slice(0, 2)}
            </button>
          )
        })}
      </div>

      <div className="flex gap-2">
        <HourSelect
          label="Start from"
          any="Any start"
          prefix="From"
          value={earliestStart}
          hours={START_HOURS.filter((hour) => latestEnd === null || hour < latestEnd)}
          onChange={(hour) => onChange({ earliestStart: hour })}
        />
        <HourSelect
          label="End by"
          any="Any end"
          prefix="Until"
          value={latestEnd}
          hours={END_HOURS.filter((hour) => earliestStart === null || hour > earliestStart)}
          onChange={(hour) => onChange({ latestEnd: hour })}
        />
      </div>

      {(daysOff.length > 0 || earliestStart !== null || latestEnd !== null) && (
        <ToggleGroup
          type="single"
          aria-label="Class days and hours are"
          value={strict ? 'must' : 'prefer'}
          onValueChange={(value: string) => value && onChange({ strict: value === 'must' })}
        >
          <ToggleGroupItem value="prefer" title="Used when it costs no module or shared class" className="h-7">Prefer</ToggleGroupItem>
          <ToggleGroupItem value="must" title="Always kept, even if a module is left out" className="h-7">Must</ToggleGroupItem>
        </ToggleGroup>
      )}
    </>
  )
}

interface HourSelectProps {
  label: string
  /** What to show when there is no limit */
  any: string
  prefix: string
  value: number | null
  hours: number[]
  onChange: (hour: number | null) => void
}

function HourSelect({ label, any, prefix, value, hours, onChange }: HourSelectProps) {
  return (
    <select
      aria-label={label}
      value={value ?? ''}
      onChange={(event) => onChange(event.target.value === '' ? null : Number(event.target.value))}
      className="h-8 min-w-0 flex-1 rounded-md border border-input bg-card px-2 font-medium outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring"
    >
      <option value="">{any}</option>
      {hours.map((hour) => <option key={hour} value={hour}>{prefix} {formatHour(hour)}</option>)}
    </select>
  )
}
