import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  createHashRouter,
  Navigate,
  Outlet,
  ScrollRestoration,
  useLocation,
  useNavigate,
  useNavigationType,
} from 'react-router-dom'
import { CommandMenu, SHORTCUT } from './components/CommandMenu'
import { Search, WifiSlash } from './components/icons'
import { TABS, type TabId } from './components/tabs'
import { Empty } from './components/ui'
import { keepTapsDuringTransitions } from './lib/taps'
import { AnalyticsPage } from './pages/Analytics'
import { ComparePage } from './pages/Compare'
import { GamePage } from './pages/Game'
import { PlayerPage } from './pages/Player'
import { PlayersPage } from './pages/Players'
import { RankingsPage } from './pages/Rankings'
import { ScoresPage } from './pages/Scores'
import { StandingsPage } from './pages/Standings'
import { TeamPage } from './pages/Team'
import { SearchPage } from './pages/Search'

const ROOTS: TabId[] = [...TABS.map((t) => t.id), 'search']
const tabOf = (pathname: string): TabId => ROOTS.find((id) => pathname.startsWith(`/${id}`)) ?? 'scores'

function Layout() {
  const location = useLocation()
  const navigate = useNavigate()
  const navType = useNavigationType()
  const tab = tabOf(location.pathname)

  // Like a UITabBarController: each tab remembers where you were.
  const lastPath = useRef<Record<string, string>>({})
  lastPath.current[tab] = location.pathname + location.search

  // Tapping the current tab pops to its root; another tab returns to where it was.
  const go = (id: TabId) => navigate(id === tab ? `/${id}` : (lastPath.current[id] ?? `/${id}`))

  // Which way the next screen slides (see "screen changes" in styles.css).
  const swiped = useRef(false)
  useEffect(() => {
    // Safari has already slid the page when you swipe back, so don't do it twice.
    const onPop = (e: PopStateEvent) => { swiped.current = (e as PopStateEvent & { hasUAVisualTransition?: boolean }).hasUAVisualTransition === true }
    window.addEventListener('popstate', onPop, { capture: true })
    return () => window.removeEventListener('popstate', onPop, { capture: true })
  }, [])
  useLayoutEffect(() => {
    document.documentElement.dataset.nav = navType !== 'POP' ? 'forward' : swiped.current ? 'none' : 'back'
    swiped.current = false
  }, [location.pathname, navType])

  useEffect(keepTapsDuringTransitions, [])

  const [searching, setSearching] = useState(false)
  const closeSearch = useCallback(() => setSearching(false), [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const field = (e.target as HTMLElement).closest?.('input, select, textarea, [contenteditable]')
      const shortcut = (e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k'
      const slash = e.key === '/' && !field && !e.metaKey && !e.ctrlKey && !e.altKey
      if (!shortcut && !slash) return
      e.preventDefault()
      setSearching((on) => (shortcut ? !on : true))
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  // Wide screens search in place; phones have a whole screen for it.
  const openTab = (id: TabId) => (id === 'search' && window.matchMedia('(min-width: 700px)').matches ? setSearching(true) : go(id))

  return (
    <div className="app">
      <header className="site-header">
        <div className="site-header-inner">
          <a className="brand" href="#/scores" aria-label="CBB Scores home" onClick={(e) => { e.preventDefault(); go('scores') }}>CBB Scores<span>.</span></a>
          <nav className="tabbar" aria-label="Sections">
            {[...TABS, { id: 'search' as TabId, label: 'Search', icon: () => <Search /> }].map((t) => (
              <a
                key={t.id}
                href={`#/${t.id}`}
                className={`tab ${t.id === tab ? 'active' : ''}`}
                aria-current={t.id === tab ? 'page' : undefined}
                aria-keyshortcuts={t.id === 'search' ? 'Meta+K Control+K' : undefined}
                onClick={(e) => {
                  // Leave opening in a new tab to the browser.
                  if (e.metaKey || e.ctrlKey || e.shiftKey) return
                  e.preventDefault()
                  openTab(t.id)
                }}
              >
                {t.icon()}
                <span>{t.label}</span>
                {t.id === 'search' && <kbd aria-hidden>{SHORTCUT}</kbd>}
              </a>
            ))}
          </nav>
        </div>
      </header>
      <main className="main">
        <div className="screen" key={location.pathname}>
          <Outlet />
        </div>
      </main>
      <CommandMenu open={searching} onClose={closeSearch} tab={tab} />
      {/* Tab roots keep their scroll across tab switches; pushed screens start at the top. */}
      <ScrollRestoration getKey={(loc) => (ROOTS.some((id) => loc.pathname === `/${id}`) ? loc.pathname + loc.search : loc.key)} />
    </div>
  )
}

function Crash() {
  return (
    <div className="content crash">
      <Empty
        icon={<WifiSlash />}
        title="Something Went Wrong"
        message="This page hit an unexpected error."
        action={{ label: 'Reload', onClick: () => window.location.reload() }}
      />
    </div>
  )
}

export const router = createHashRouter([
  { path: 'exclude', element: <AnalyticsPage exclude /> },
  { path: 'analytics', element: <AnalyticsPage /> },
  {
    element: <Layout />,
    errorElement: <Crash />,
    children: [
      { index: true, element: <Navigate to="/scores" replace /> },
      { path: 'scores', element: <ScoresPage /> },
      { path: 'players', element: <PlayersPage /> },
      { path: 'rankings', element: <RankingsPage /> },
      { path: 'standings', element: <StandingsPage /> },
      { path: 'search', element: <SearchPage /> },
      { path: ':tab/game/:id', element: <GamePage /> },
      { path: ':tab/team/:id', element: <TeamPage /> },
      { path: ':tab/player/:id', element: <PlayerPage /> },
      { path: ':tab/compare', element: <ComparePage /> },
      { path: '*', element: <Navigate to="/scores" replace /> },
    ],
  },
])
