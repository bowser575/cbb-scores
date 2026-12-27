import type { ReactNode } from 'react'
import { useParams } from 'react-router-dom'
import { CalendarDay, ListNumber, People, Table } from './icons'

export type TabId = 'scores' | 'players' | 'rankings' | 'standings' | 'search'

export const TABS: { id: TabId; label: string; icon: () => ReactNode }[] = [
  { id: 'scores', label: 'Scores', icon: () => <CalendarDay day={new Date().getDate()} /> },
  { id: 'players', label: 'Players', icon: () => <People /> },
  { id: 'rankings', label: 'Rankings', icon: () => <ListNumber /> },
  { id: 'standings', label: 'Standings', icon: () => <Table /> },
]

/** iOS 26 puts search in its own round button beside the tab bar. */
export const SEARCH_TAB = { id: 'search' as TabId, label: 'Search' }

export const tabInfo = (id: string | undefined) => TABS.find((t) => t.id === id) ?? (id === 'search' ? SEARCH_TAB : TABS[0])

/**
 * The tab this screen was opened from, for building links. Always a known tab: an address can put
 * anything there, and "%2Fevil.com" would turn links into "//evil.com/…", which leave the site.
 */
export const useTab = () => tabInfo(useParams().tab)
