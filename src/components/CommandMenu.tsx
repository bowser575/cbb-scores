import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useHref, useNavigate } from 'react-router-dom'
import { splitName, teamsById } from '../lib/directory'
import { find, PAGES } from '../lib/find'
import { useFavorites, useResource } from '../lib/hooks'
import { playerFeed } from '../lib/players'
import { ChevronRight, Search } from './icons'
import { TeamLogo } from './ui'

const MAC = /Mac|iPhone|iPad/.test(navigator.platform)
export const SHORTCUT = MAC ? '⌘K' : 'Ctrl K'

interface Option {
  id: string
  title: string
  detail?: string
  to: string
  icon: ReactNode
}

/** A search box over the page that goes to any team, player or page. Opens with ⌘K, Ctrl+K or "/". */
export function CommandMenu({ open, onClose, tab }: { open: boolean; onClose: () => void; /** Section that teams and players open in. */ tab: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (!open) return
    const el = dialog.current!
    // The browser's own modal keeps focus inside, closes on Escape and gives focus back afterwards.
    if (!el.open) el.showModal()
    document.documentElement.classList.add('modal-open')
    return () => {
      el.close()
      document.documentElement.classList.remove('modal-open')
    }
  }, [open])
  return (
    <dialog ref={dialog} className="command" aria-label="Search" onClose={onClose} onClick={(e) => e.target === e.currentTarget && onClose()}>
      {open && <Finder tab={tab} onClose={onClose} />}
    </dialog>
  )
}

function Finder({ tab, onClose }: { tab: string; onClose: () => void }) {
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const { data: feed, error } = useResource('players', playerFeed)
  const favorites = useFavorites()
  const navigate = useNavigate()
  const list = useRef<HTMLDivElement>(null)
  const typed = query.trim() !== ''

  const groups = useMemo(() => {
    const team = (id: string): Option => {
      const { school, mascot } = splitName(teamsById.get(id)!)
      return { id: `team-${id}`, title: school, detail: mascot, to: `/${tab}/team/${id}`, icon: <TeamLogo id={id} size={24} /> }
    }
    const page = (p: { title: string; to: string }): Option => ({ id: `page-${p.to}`, title: p.title, to: p.to, icon: <ChevronRight className="command-go" /> })
    if (!typed) {
      return [
        { name: 'My Teams', options: favorites.ids.filter((id) => teamsById.has(id)).map(team) },
        { name: 'Go to', options: PAGES.map(page) },
      ].filter((g) => g.options.length)
    }
    const found = find(query, feed?.players)
    return [
      { name: 'Teams', options: found.teams.slice(0, 5).map((t) => team(t.id)) },
      {
        name: 'Players',
        options: found.players.slice(0, 6).map((p) => ({
          id: `player-${p.id}`,
          title: p.name,
          detail: [teamsById.get(p.team)?.name, p.year, p.role].filter(Boolean).join(' · '),
          to: `/${tab}/player/${p.id}`,
          icon: <TeamLogo id={p.team} size={24} />,
        })),
      },
      { name: 'Pages', options: found.pages.slice(0, 5).map(page) },
    ].filter((g) => g.options.length)
  }, [query, typed, feed, favorites.ids, tab])
  const options = groups.flatMap((g) => g.options)
  const current = options[Math.min(active, options.length - 1)]

  useEffect(() => {
    if (current) document.getElementById(current.id)?.scrollIntoView({ block: 'nearest' })
  }, [current?.id])

  const go = (o: Option) => {
    const back = document.title.split(' · ')[0]
    onClose()
    navigate(o.to, { state: { back }, viewTransition: true })
  }
  const onKeyDown = (e: KeyboardEvent) => {
    // Enter while composing accents or other scripts only accepts the text.
    if (e.nativeEvent.isComposing || !options.length) return
    const at = options.indexOf(current)
    const to = { ArrowDown: at + 1, ArrowUp: at - 1 }[e.key]
    if (to != null) {
      e.preventDefault()
      setActive((to + options.length) % options.length)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      go(current)
    }
  }

  const waiting = typed && !feed && !error
  const count = `${options.length} ${options.length === 1 ? 'result' : 'results'}`
  return (
    <>
      <div className="command-box">
        <Search />
        <input
          autoFocus
          type="text"
          role="combobox"
          aria-expanded={options.length > 0}
          aria-controls="command-list"
          aria-activedescendant={current?.id}
          aria-autocomplete="list"
          aria-label="Search teams, players and pages"
          placeholder="Search teams, players and pages…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setActive(0)
            list.current?.scrollTo(0, 0)
          }}
          onKeyDown={onKeyDown}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint="go"
        />
        <button className="command-close" onClick={onClose} aria-label="Close search">Esc</button>
      </div>
      <div ref={list} id="command-list" className="command-list" role="listbox" aria-label="Results">
        {groups.map((g) => (
          <div key={g.name} role="group" aria-label={g.name}>
            <div className="command-group" aria-hidden>{g.name}</div>
            {g.options.map((o) => (
              <OptionLink key={o.id} option={o} active={o === current} onPoint={() => setActive(options.indexOf(o))} onGo={() => go(o)} />
            ))}
          </div>
        ))}
      </div>
      {typed && !options.length && !waiting && <p className="command-none">No results for “{query.trim()}”</p>}
      {waiting && <p className="command-none">Loading players…</p>}
      <span className="sr-only" role="status">{typed && !waiting ? (options.length ? count : 'No results') : ''}</span>
    </>
  )
}

function OptionLink({ option, active, onPoint, onGo }: { option: Option; active: boolean; onPoint: () => void; onGo: () => void }) {
  return (
    <a
      id={option.id}
      role="option"
      aria-selected={active}
      tabIndex={-1}
      href={useHref(option.to)}
      className="command-option"
      onMouseMove={active ? undefined : onPoint}
      onClick={(e) => {
        // Leave opening in a new tab to the browser.
        if (e.metaKey || e.ctrlKey || e.shiftKey) return
        e.preventDefault()
        onGo()
      }}
    >
      <span className="command-icon">{option.icon}</span>
      <b>{option.title}</b>
      {option.detail && <small>{option.detail}</small>}
    </a>
  )
}
