import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import type { To } from 'react-router-dom'
import { configured } from '../lib/analytics'
import { logoURL } from '../lib/espn'
import { useDarkMode } from '../lib/hooks'
import { Check, ChevronRight, People } from './icons'
import { Link } from './Link'

/* ---------- team logo ---------- */

export function TeamLogo({ id, size = 28 }: { id: string; size?: number }) {
  const dark = useDarkMode()
  const [failed, setFailed] = useState<'dark' | 'all' | null>(null)
  const style = { width: size, height: size }
  if (!id || failed === 'all') return <span className="logo logo-empty" style={style} />
  const useDark = dark && failed !== 'dark'
  return (
    <img
      className="logo"
      style={style}
      src={logoURL(id, size, useDark)}
      alt=""
      loading="lazy"
      decoding="async"
      onError={() => setFailed(useDark ? 'dark' : 'all')}
    />
  )
}

/* ---------- player photo ---------- */

export function Headshot({ src }: { src: string | null }) {
  const [failed, setFailed] = useState(false)
  if (!src || failed) return <span className="headshot headshot-empty"><People /></span>
  return <img className="headshot" src={src} alt="" onError={() => setFailed(true)} />
}

/* ---------- segmented control ---------- */

export function Segmented<T extends string | boolean>({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: T; label: ReactNode }[]
  value: T
  onChange: (value: T) => void
  label: string
}) {
  const index = Math.max(0, options.findIndex((o) => o.value === value))
  return (
    <div className="seg" role="radiogroup" aria-label={label}>
      {options.map((o, i) => (
        <button
          key={String(o.value)}
          role="radio"
          aria-checked={i === index}
          className={i === index ? 'on' : undefined}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

/* ---------- glass controls ---------- */

/** A round Liquid Glass toolbar button holding one icon. */
export function GlassButton({
  label,
  onClick,
  children,
  className = '',
  pressed,
  disabled,
}: {
  label: string
  onClick: () => void
  children: ReactNode
  className?: string
  pressed?: boolean
  disabled?: boolean
}) {
  return (
    <button className={`glass glass-circle ${className}`} onClick={onClick} aria-label={label} aria-pressed={pressed} disabled={disabled}>
      {children}
    </button>
  )
}

/* ---------- lists ---------- */

export function Section({
  header,
  footer,
  children,
  flush,
  plain,
}: {
  header?: ReactNode
  footer?: ReactNode
  children: ReactNode
  flush?: boolean
  /** Edge-to-edge rows on phones (the scores list), rounded card on wider screens. */
  plain?: boolean
}) {
  return (
    <section className="section">
      {header && <h2 className="section-header">{header}</h2>}
      {flush ? children : <div className={`list ${plain ? 'plain' : ''}`}>{children}</div>}
      {footer && <div className="section-footer">{footer}</div>}
    </section>
  )
}

export function Row({
  to,
  state,
  children,
  className = '',
  inset,
}: {
  to?: To
  state?: unknown
  children: ReactNode
  className?: string
  /** Where the separator above the next row starts, to line up with text instead of an icon. */
  inset?: number
}) {
  const style = inset != null ? ({ '--sep-inset': `${inset}px` } as CSSProperties) : undefined
  if (to) {
    return (
      <Link to={to} state={state} className={`row row-link ${className}`} style={style}>
        {children}
        <ChevronRight className="chevron" />
      </Link>
    )
  }
  return (
    <div className={`row ${className}`} style={style}>
      {children}
    </div>
  )
}

/* ---------- status ---------- */

export function Spinner({ block }: { block?: boolean }) {
  const s = (
    <span className="spinner" role="progressbar" aria-label="Loading">
      {Array.from({ length: 8 }, (_, i) => (
        <i key={i} style={{ '--i': i } as CSSProperties} />
      ))}
    </span>
  )
  return block ? <div className="spinner-block">{s}</div> : s
}

export function Empty({ icon, title, message, action }: { icon?: ReactNode; title: string; message?: string; action?: { label: string; onClick: () => void } }) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <div className="empty-title">{title}</div>
      {message && <div className="empty-message">{message}</div>}
      {action && (
        <button className="text-button" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  )
}

export function UpsetBadge({ live }: { live?: boolean }) {
  return (
    <span className={`upset ${live ? 'live' : ''}`}>
      <i />
      Upset
    </span>
  )
}

/** Shown under the screens with team logos and betting lines. */
export function Disclaimer({ aboveFab }: { aboveFab?: boolean }) {
  return (
    <p className={`disclaimer ${aboveFab ? 'above-fab' : ''}`}>
      Not affiliated with the NCAA, ESPN, or any school or sportsbook. Team names and logos are trademarks of their
      owners. Data and odds from ESPN; odds are for information only.
      {configured && <> <a href="#/analytics">Analytics preferences</a></>}
    </p>
  )
}

/* ---------- pull-down menu ---------- */

export type MenuItem<T> = { value: T; label: string } | 'divider'

export function Menu<T extends string | number>({
  items,
  value,
  onChange,
  children,
  label,
  className = '',
}: {
  items: MenuItem<T>[]
  value: T
  onChange: (value: T) => void
  children: ReactNode
  label: string
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<CSSProperties>({})
  const typed = useRef({ text: '', at: 0 })

  useLayoutEffect(() => {
    if (!open) return setPos({})
    if (!button.current || !panel.current) return
    const r = button.current.getBoundingClientRect()
    // Buttons in the lower half (the floating filter) open their menu upward.
    const above = r.top > window.innerHeight / 2
    // Line up with the button's outer edge, and never run off the screen.
    const fromLeft = (r.left + r.right) / 2 < window.innerWidth / 2
    const width = panel.current.offsetWidth
    const left = Math.max(8, Math.min(fromLeft ? r.left : r.right - width, window.innerWidth - width - 8))
    setPos({
      left,
      ...(above
        ? { bottom: window.innerHeight - r.top + 8, maxHeight: `min(${r.top - 60}px, 520px)` }
        : { top: r.bottom + 8, maxHeight: `min(${window.innerHeight - r.bottom - 24}px, 520px)` }),
      transformOrigin: `${above ? 'bottom' : 'top'} ${fromLeft ? 'left' : 'right'}`,
    })
  }, [open])

  // Once positioned (and so scrollable), bring the current choice into view and let the keyboard take over from it.
  useLayoutEffect(() => {
    if (!open || !pos.maxHeight) return
    const el = panel.current
    const checked = el?.querySelector<HTMLElement>('[aria-checked="true"]')
    if (el && checked) el.scrollTop = checked.offsetTop - (el.clientHeight - checked.offsetHeight) / 2
    ;(checked ?? el?.querySelector<HTMLElement>('.menu-item'))?.focus({ preventScroll: true })
  }, [open, pos])

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const options = [...e.currentTarget.querySelectorAll<HTMLElement>('.menu-item')]
    const at = options.indexOf(document.activeElement as HTMLElement)
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: options.length - 1 }[e.key]
    if (to != null) {
      e.preventDefault()
      options[(to + options.length) % options.length].focus()
    } else if (e.key === 'Tab') {
      e.preventDefault()
      setOpen(false)
      button.current?.focus()
    } else if (/^\S$/.test(e.key) && !e.metaKey && !e.ctrlKey && !e.altKey) {
      // Typing jumps to the choice that starts that way.
      const text = (e.timeStamp - typed.current.at < 700 ? typed.current.text : '') + e.key.toLowerCase()
      typed.current = { text, at: e.timeStamp }
      options.find((o) => o.textContent?.toLowerCase().startsWith(text))?.focus()
    }
  }

  useEffect(() => {
    if (!open) return
    const close = (e: Event) => {
      if (e.type === 'keydown' && (e as unknown as KeyboardEvent).key !== 'Escape') return
      if (e.type === 'pointerdown' && (panel.current?.contains(e.target as Node) || button.current?.contains(e.target as Node))) return
      setOpen(false)
      if (e.type === 'keydown') button.current?.focus()
    }
    const onResize = () => setOpen(false)
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', close)
    window.addEventListener('resize', onResize)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('keydown', close)
      window.removeEventListener('resize', onResize)
    }
  }, [open])

  return (
    <>
      <button
        ref={button}
        className={`menu-button ${className}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key !== 'ArrowDown' || open) return
          e.preventDefault()
          setOpen(true)
        }}
      >
        {children}
      </button>
      {open &&
        createPortal(
          <div ref={panel} className="menu" role="menu" aria-label={label} style={pos} onKeyDown={onKeyDown}>
            {items.map((item, i) =>
              item === 'divider' ? (
                <div key={`d${i}`} className="menu-divider" />
              ) : (
                <button
                  key={String(item.value)}
                  role="menuitemradio"
                  aria-checked={item.value === value}
                  className="menu-item"
                  onClick={() => {
                    onChange(item.value)
                    setOpen(false)
                    button.current?.focus()
                  }}
                >
                  <span className="menu-check">{item.value === value && <Check />}</span>
                  {item.label}
                </button>
              ),
            )}
          </div>,
          document.body,
        )}
    </>
  )
}

/* ---------- modal sheet ---------- */

export function Sheet({ open, onClose, children, label }: { open: boolean; onClose: () => void; children: ReactNode; label: string }) {
  const [closing, setClosing] = useState(false)
  const [mounted, setMounted] = useState(open)

  if (open && !mounted) setMounted(true)
  if (open && closing) setClosing(false)
  if (!open && mounted && !closing) setClosing(true)

  useEffect(() => {
    if (!mounted) return
    const onKey = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    document.documentElement.classList.add('modal-open')
    return () => {
      document.removeEventListener('keydown', onKey)
      document.documentElement.classList.remove('modal-open')
    }
  }, [mounted, onClose])

  if (!mounted) return null
  return createPortal(
    <div
      className={`sheet-root ${closing ? 'closing' : ''}`}
      onAnimationEnd={(e) => {
        if (closing && e.target === e.currentTarget.lastElementChild) {
          setClosing(false)
          setMounted(false)
        }
      }}
    >
      <div className="sheet-backdrop" onClick={onClose} />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={label}>
        {children}
      </div>
    </div>,
    document.body,
  )
}
