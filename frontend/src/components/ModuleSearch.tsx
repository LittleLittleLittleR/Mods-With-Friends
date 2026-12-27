import { useEffect, useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { fetchModuleList, searchModules, type ModuleInfo } from '@/lib/api'

// The list has thousands of modules, so it is loaded once and shared by all friends
let moduleList: Promise<ModuleInfo[]> | null = null

function loadModuleList() {
  moduleList ??= fetchModuleList().catch((error) => {
    moduleList = null // so that the next try loads it again
    throw error
  })
  return moduleList
}

interface Props {
  semester: number
  taken: string[]
  onAdd: (code: string) => void
  onClose: () => void
}

/** A search box that adds modules by code or title. It stays open so that several can be added. */
export function ModuleSearch({ semester, taken, onAdd, onClose }: Props) {
  const [query, setQuery] = useState('')
  const [modules, setModules] = useState<ModuleInfo[] | null>(null)
  const [failed, setFailed] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const load = () => {
    setFailed(false)
    loadModuleList().then(setModules, () => setFailed(true))
  }
  useEffect(load, [])

  const results = searchModules(modules ?? [], semester, query, taken)
  const add = (code: string) => {
    onAdd(code)
    setQuery('')
    input.current?.focus() // the clicked result is gone, so go back to the search box
  }

  return (
    <div
      className="flex flex-col gap-1 rounded-lg border p-2"
      onKeyDown={(event) => event.key === 'Escape' && onClose()}
    >
      <form onSubmit={(event) => { event.preventDefault(); if (results[0]) add(results[0].moduleCode) }}>
        <Input
          autoFocus
          ref={input}
          aria-label="Search modules"
          placeholder="Code or title, e.g. CS2100"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </form>
      {failed ? (
        <p role="alert" className="flex items-center justify-between px-2 text-destructive">
          Could not load modules.
          <Button variant="link" size="sm" onClick={load}>Try again</Button>
        </p>
      ) : query.trim() && (
        <ul className="max-h-60 overflow-y-auto">
          {results.map((m) => (
            <li key={m.moduleCode}>
              <Button
                variant="ghost"
                className="h-auto min-h-9 w-full justify-start text-left whitespace-normal"
                onClick={() => add(m.moduleCode)}
              >
                <span className="font-semibold">{m.moduleCode}</span>
                <span className="font-normal text-muted-foreground">{m.title}</span>
              </Button>
            </li>
          ))}
          {results.length === 0 && (
            <li className="px-3 py-2 text-muted-foreground">
              {modules ? `No match in semester ${semester}` : 'Loading modules…'}
            </li>
          )}
        </ul>
      )}
    </div>
  )
}
