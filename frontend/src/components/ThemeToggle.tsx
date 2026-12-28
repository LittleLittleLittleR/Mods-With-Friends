import { Moon, Sun } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'

/** Switches between the dark and light theme, and remembers the choice. index.html applies it on the next visit. */
export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))

  const toggle = () => {
    document.documentElement.classList.toggle('dark', !dark)
    setDark(!dark)
    try {
      localStorage.setItem('theme', dark ? 'light' : 'dark')
    } catch {
      // The browser blocks storage, so the choice lasts until the page is closed
    }
  }

  const label = `Switch to ${dark ? 'light' : 'dark'} theme`
  return (
    <Button variant="ghost" size="icon" aria-label={label} title={label} onClick={toggle}>
      {dark ? <Sun /> : <Moon />}
    </Button>
  )
}
