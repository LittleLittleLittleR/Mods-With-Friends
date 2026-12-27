import { cn } from '@/lib/utils'
import { formatHour, getPosition, moduleColor, type Block, type Range } from '@/lib/timetable'

interface Props {
  name: string
  blocks: Block[]
  range: Range
  colors: Map<string, number>
  selected: boolean
  onSelect: () => void
}

/** A small picture of one timetable option. Clicking it shows the option in full. */
export function OptionCard({ name, blocks, range, colors, selected, onSelect }: Props) {
  const days = new Set(blocks.map((b) => b.day)).size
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
              block.who.length > 1 ? 'bg-module-mid' : 'border-dashed bg-card',
            )}
          />
        ))}
      </span>
      <span className="flex flex-wrap gap-x-3.5 text-muted-foreground">
        {blocks.length === 0 ? 'No classes' : (
          <>
            <span><b className="text-foreground">{days}</b> {days === 1 ? 'day' : 'days'}</span>
            <span>
              {formatHour(Math.min(...blocks.map((b) => b.start)))} to {formatHour(Math.max(...blocks.map((b) => b.end)))}
            </span>
          </>
        )}
      </span>
    </button>
  )
}
