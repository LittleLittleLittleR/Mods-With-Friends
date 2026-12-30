import { Plus, X } from 'lucide-react'
import { useRef, useState } from 'react'

import { ClassTimes } from '@/components/ClassTimes'
import { ModuleSearch } from '@/components/ModuleSearch'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Switch } from '@/components/ui/switch'
import type { Friend } from '@/lib/api'
import { MAX_MODULES, MAX_NAME_LENGTH } from '@/lib/entries'
import { moduleColor } from '@/lib/timetable'

interface Props {
  friend: Friend
  initial: string
  semester: number
  colors: Map<string, number>
  onChange: (changes: Partial<Friend>) => void
  /** Changes the semester for everyone */
  onSemesterChange: (semester: number) => void
  /** Missing when this is the only friend */
  onRemove?: () => void
}

/** One friend's name, class times, lunch setting and modules */
export function FriendCard({ friend, initial, semester, colors, onChange, onSemesterChange, onRemove }: Props) {
  const [searching, setSearching] = useState(false)
  const addButton = useRef<HTMLButtonElement>(null)
  const label = friend.name.trim() || 'this friend'
  const full = friend.modules.length >= MAX_MODULES

  return (
    <Card role="group" aria-label={label}>
      <div className="flex items-center gap-2">
        <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-secondary font-bold text-secondary-foreground">
          {initial}
        </span>
        <input
          aria-label="Name"
          placeholder="Name"
          maxLength={MAX_NAME_LENGTH}
          value={friend.name}
          onChange={(event) => onChange({ name: event.target.value })}
          className="h-9 min-w-0 flex-1 rounded-md border border-transparent px-2 text-base font-semibold outline-none hover:border-border focus-visible:ring-[3px] focus-visible:ring-ring"
        />
        {onRemove && (
          <Button variant="ghost" size="icon" aria-label={`Remove ${label}`} onClick={onRemove}>
            <X />
          </Button>
        )}
      </div>

      <div className="flex h-8 items-center gap-3">
        <label className="flex items-center gap-2 font-medium">
          <Switch checked={friend.setLunch} onCheckedChange={(setLunch) => onChange({ setLunch })} />
          Set Lunch
        </label>
        {friend.setLunch && (
          <Button
            variant="outline"
            size="sm"
            aria-label={`Lunch lasts ${friend.lunchHours} h. Change`}
            // Lunch falls between 12:00 and 14:00, so it can last 1 or 2 hours
            onClick={() => onChange({ lunchHours: friend.lunchHours === 1 ? 2 : 1 })}
          >
            {friend.lunchHours} h
          </Button>
        )}
      </div>

      <ClassTimes friend={friend} onChange={onChange} />

      {friend.modules.length > 0 && (
        <ul aria-label="Modules" className="flex flex-col gap-1.5">
          {friend.modules.map((code) => {
            const skips = friend.skipLectures.includes(code)
            const others = friend.skipLectures.filter((m) => m !== code)
            return (
              <li
                key={code}
                style={moduleColor(colors.get(code))}
                className="flex h-9 items-center rounded-md bg-module-soft pl-2.5 text-module-ink"
              >
                <span className="flex-1 truncate font-semibold">{code}</span>
                <label className="flex items-center gap-2" title="Off: lectures stay in the timetable, marked Not going, and never limit it">
                  Lectures
                  <Switch
                    aria-label={`${label} goes to ${code} lectures`}
                    checked={!skips}
                    onCheckedChange={(goes) => onChange({ skipLectures: goes ? others : [...others, code] })}
                  />
                </label>
                <button
                  type="button"
                  aria-label={`Remove ${code} for ${label}`}
                  onClick={() => onChange({ modules: friend.modules.filter((m) => m !== code), skipLectures: others })}
                  className="ml-1 grid size-8 place-items-center rounded-md outline-none hover:opacity-60 focus-visible:ring-[3px] focus-visible:ring-ring"
                >
                  <X className="size-3.5" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {!full && (
        <Button
          ref={addButton}
          variant="outline"
          size="sm"
          aria-expanded={searching}
          className="self-start border-dashed border-input text-primary"
          onClick={() => setSearching(!searching)}
        >
          {searching ? 'Done' : <><Plus /> Add</>}
        </Button>
      )}

      {searching && !full && (
        <ModuleSearch
          semester={semester}
          taken={friend.modules}
          onAdd={(code) => {
            onChange({ modules: [...friend.modules, code] })
            if (friend.modules.length + 1 >= MAX_MODULES) setSearching(false)
          }}
          onSemesterChange={onSemesterChange}
          onClose={() => {
            setSearching(false)
            addButton.current?.focus()
          }}
        />
      )}
    </Card>
  )
}
