import { conferenceItems, splitName, teams, teamsById, type TeamInfo } from './directory'
import { findPlayers, fold, type PlayerStats } from './players'

/* Search across teams, players and pages. */

export interface PageInfo {
  title: string
  to: string
  /** Other words that should find it. */
  words?: string
}

export const PAGES: PageInfo[] = [
  { title: 'Scores', to: '/scores', words: 'scoreboard games today live' },
  { title: 'Players', to: '/players', words: 'leaders leaderboard stats finder' },
  { title: 'Compare players', to: '/players/compare' },
  { title: 'HoopsDB ratings', to: '/rankings?list=model&view=ratings', words: 'rankings net efficiency tempo' },
  { title: 'HoopsDB picks', to: '/rankings?list=model&view=picks', words: 'rankings predictions projections' },
  { title: 'AP Top 25', to: '/rankings?list=ap', words: 'rankings poll' },
  { title: 'Coaches Poll', to: '/rankings?list=usa', words: 'rankings usa' },
  { title: 'T-Rank', to: '/rankings?list=trank', words: 'rankings trank torvik bart' },
  { title: 'Standings', to: '/standings', words: 'conferences' },
  { title: 'My Teams', to: '/teams', words: 'favorites starred' },
]
const CONFERENCE_PAGES: PageInfo[] = conferenceItems.flatMap(({ value, label }) => [
  { title: `${label} standings`, to: `/standings?conf=${value}` },
  { title: `${label} ratings`, to: `/rankings?list=model&view=ratings&conf=${value}`, words: 'rankings' },
])

const wordsIn = (s: string) => fold(s).split(' ').filter(Boolean)
/** Every word typed starts a word of the text. */
const starts = (typed: string[], text: string[]) => typed.every((t) => text.some((w) => w.startsWith(t)))

/** Best matches first: the exact name or abbreviation, names that start that way, then the rest in order. */
function findTeams(typed: string[]): TeamInfo[] {
  const query = typed.join(' ')
  return teams
    .filter((t) => starts(typed, wordsIn(`${t.full} ${t.name} ${t.abbr}`)))
    .map((team) => {
      const names = [team.name, team.abbr, splitName(team).school].map(fold)
      return { team, place: names.includes(query) ? 0 : names.some((n) => n.startsWith(query)) ? 1 : 2 }
    })
    .sort((a, b) => a.place - b.place)
    .map(({ team }) => team)
}

/** Matches on the player's own name come before everyone on a matching team; regulars come first in each. */
function sortPlayers(found: PlayerStats[], typed: string[]) {
  const named = new Set(found.filter((p) => starts(typed, wordsIn(p.name))))
  return found.sort((a, b) => Number(named.has(b)) - Number(named.has(a)) || b.minPct - a.minPct)
}

export interface Found {
  teams: TeamInfo[]
  players: PlayerStats[]
  pages: PageInfo[]
}

/** What a search turns up. Words match from their start; if nothing does, letters inside words count too. */
export function find(query: string, players: PlayerStats[] = []): Found {
  const typed = wordsIn(query)
  if (!typed.length) return { teams: [], players: [], pages: [] }
  const found: Found = {
    teams: findTeams(typed),
    players: sortPlayers(players.filter((p) => starts(typed, wordsIn(`${p.name} ${teamsById.get(p.team)?.full ?? ''}`))), typed),
    pages: [...PAGES, ...CONFERENCE_PAGES].filter((p) => starts(typed, wordsIn(`${p.title} ${p.words ?? ''}`))),
  }
  if (found.teams.length || found.players.length || found.pages.length) return found
  return {
    teams: teams.filter((t) => typed.every((w) => fold(`${t.full} ${t.name} ${t.abbr}`).includes(w))),
    players: sortPlayers(findPlayers(players, query), typed),
    pages: [],
  }
}
