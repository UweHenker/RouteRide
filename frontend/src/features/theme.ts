import { useCallback, useState } from 'react'

/** Colour scheme of the performance cockpit (#203, ADR 0051). Only presentation; stored per browser. */
export type Theme = 'light' | 'dark'
export const THEME_KEY = 'routeride.theme'

function storedTheme(): Theme | null {
  try {
    const value = window.localStorage.getItem(THEME_KEY)
    return value === 'light' || value === 'dark' ? value : null
  } catch { return null }
}

/** Stored choice; without one the operating system's preference; light if that is unknown. */
export function initialTheme(): Theme {
  const stored = storedTheme()
  if (stored) return stored
  const dark = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-color-scheme: dark)').matches
  return dark ? 'dark' : 'light'
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme
  document.documentElement.style.colorScheme = theme
}

export function storeTheme(theme: Theme): boolean {
  try { window.localStorage.setItem(THEME_KEY, theme); return true } catch { return false }
}

export default function useTheme() {
  const [theme, setTheme] = useState<Theme>(() => {
    const current = document.documentElement.dataset.theme
    return current === 'light' || current === 'dark' ? current : initialTheme()
  })
  const [persisted, setPersisted] = useState(true)
  const choose = useCallback((next: Theme) => {
    applyTheme(next)
    setPersisted(storeTheme(next))
    setTheme(next)
  }, [])
  return { theme, choose, persisted }
}
