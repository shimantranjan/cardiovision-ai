import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Monitor, Moon, Sun } from 'lucide-react'

const STORAGE_KEY = 'cardiovision-theme'
const mediaQuery = '(prefers-color-scheme: dark)'
const choices = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
] as const

type Preference = typeof choices[number]['value']

function readPreference(): Preference {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    return saved === 'light' || saved === 'dark' ? saved : 'system'
  } catch {
    return 'system'
  }
}

export function ThemeSelector() {
  const [preference, setPreference] = useState(readPreference)
  const [open, setOpen] = useState(false)
  const region = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const firstChoice = useRef<HTMLInputElement>(null)
  const selected = choices.find(choice => choice.value === preference) ?? choices[2]
  const Icon = selected.icon

  useEffect(() => {
    const appearance = matchMedia(mediaQuery)
    function apply() {
      const dark = preference === 'dark' || (preference === 'system' && appearance.matches)
      document.documentElement.dataset.theme = dark ? 'dark' : 'light'
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#000000' : '#F5F8FA')
    }
    apply()
    appearance.addEventListener('change', apply)
    return () => appearance.removeEventListener('change', apply)
  }, [preference])

  useEffect(() => {
    const sync = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY || event.key === null) setPreference(readPreference())
    }
    addEventListener('storage', sync)
    return () => removeEventListener('storage', sync)
  }, [])

  useEffect(() => {
    if (!open) return
    firstChoice.current?.focus()
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !region.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', closeOutside)
    return () => document.removeEventListener('pointerdown', closeOutside)
  }, [open])

  function choose(value: Preference) {
    setPreference(value)
    try { localStorage.setItem(STORAGE_KEY, value) } catch {}
  }

  return <div ref={region} className="theme-chooser"
    onBlur={event => {
      if (event.relatedTarget instanceof Node && !event.currentTarget.contains(event.relatedTarget)) setOpen(false)
    }}
    onKeyDown={event => {
      if (event.key === 'Escape' && open) {
        event.preventDefault()
        setOpen(false)
        trigger.current?.focus()
      }
    }}>
    <button ref={trigger} type="button" className="header-control theme-trigger" aria-label={`Color theme: ${selected.label}`}
      aria-expanded={open} aria-controls={open ? 'theme-options' : undefined} onClick={() => setOpen(value => !value)}>
      <Icon size={17} /><ChevronDown size={12} className="theme-chevron" />
    </button>
    {open && <fieldset id="theme-options" className="theme-options">
      <legend className="sr-only">Color theme</legend>
      <p>Appearance</p>
      {choices.map(({ value, label, icon: OptionIcon }) => <label key={value} className="theme-option">
        <input type="radio" name="theme" ref={value === preference ? firstChoice : undefined} checked={value === preference}
          value={value} onChange={() => choose(value)} />
        <OptionIcon size={16} /><span>{label}</span>{value === preference && <Check size={15} />}
      </label>)}
    </fieldset>}
  </div>
}
