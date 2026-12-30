import { cn } from '@/lib/utils'
import { formatHour, getPosition, moduleColor, type Block, type Range, type Stats } from '@/lib/timetable'

interface Props {
  name: string
  blocks: Block[]
  stats: Stats | null
  /** Why this option is worth a look */
  reason: string | null
  range: Range
  colors: Map<string, number>
  selected: boolean
  onSelect: () => void
}

/** A small picture of one timetable option. Clicking it shows the option in full. */
export function OptionCard({ name, blocks, stats, reason, range, colors, selected, onSelect }: Props) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      className={cn(
        'flex flex-col gap-2.5 rounded-xl border bg-card p-3.5 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring',
        selected && 'border-primary ring-1 ring-primary',
      )}
    >
      <span className="flex w-full justify-between font-semibold">
        {name}
        {selected && <span className="text-primary">Showing</span>}
      </span>
      <span aria-hidden className="relative block h-24 w-full overflow-hidden rounded-md bg-background">
        {blocks.map((block, i) => (
          <span
            key={i}
            style={{ ...getPosition(block, range), ...moduleColor(colors.get(block.moduleCode)) }}
            className={cn(
              'absolute rounded-[3px] border border-module-mid',
              block.going && block.who.length > 1 ? 'bg-module-mid' : 'border-dashed bg-card',
              !block.going && 'opacity-40',
            )}
          />
        ))}
      </span>
      {reason && <span className="font-medium text-secondary-foreground">{reason}</span>}
      <span className="flex flex-wrap gap-x-3.5 text-muted-foreground">
        {stats === null ? 'No classes' : (
          <>
            <span><b className="text-foreground">{stats.days}</b> {stats.days === 1 ? 'day' : 'days'}{stats.people > 1 && ' each'}</span>
            <span title="Average start and finish of a day">about {formatHour(stats.start)} to {formatHour(stats.end)}</span>
          </>
        )}
      </span>
    </button>
  )
}
