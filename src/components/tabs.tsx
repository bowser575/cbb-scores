import type { ReactNode } from 'react'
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
