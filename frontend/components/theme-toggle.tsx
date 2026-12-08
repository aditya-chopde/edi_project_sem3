'use client'

import { Moon, Sun } from 'lucide-react'
import { useTheme } from '@/components/theme-provider'
import { cn } from '@/lib/utils'

type ThemeToggleProps = {
  className?: string
  showLabel?: boolean
}

export function ThemeToggle({ className, showLabel = false }: ThemeToggleProps) {
  const { theme, mounted, toggleTheme } = useTheme()
  const isDark = mounted && theme === 'dark'
  const nextLabel = isDark ? 'Switch to light mode' : 'Switch to dark mode'

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={nextLabel}
      aria-pressed={isDark}
      title={nextLabel}
      className={cn(
        'theme-toggle',
        isDark && 'is-dark',
        showLabel && 'has-label',
        className,
      )}
    >
      <span className="theme-toggle-track" aria-hidden="true">
        <Sun className="theme-toggle-icon theme-toggle-sun" size={15} />
        <Moon className="theme-toggle-icon theme-toggle-moon" size={15} />
      </span>
      {showLabel ? (
        <span className="theme-toggle-text">
          {isDark ? 'Dark' : 'Light'}
        </span>
      ) : null}
    </button>
  )
}
