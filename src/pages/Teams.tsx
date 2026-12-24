import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ClearCircle, Search, Star } from '../components/icons'
import { Page } from '../components/Page'
import { Empty, Row, Section, TeamLogo } from '../components/ui'
import { splitName, teams, teamsById, type TeamInfo } from '../lib/directory'
import { find } from '../lib/find'
import { useFavorites, useResource } from '../lib/hooks'
import { playerFeed } from '../lib/players'

/** Starred teams. Their games are pinned to the top of Scores. */
export function TeamsPage() {
  const favorites = useFavorites()
  const navigate = useNavigate()
  const mine = teams.filter((t) => favorites.has(t.id))

  return (
    <Page title="My Teams" large subtitle={mine.length ? `${mine.length} starred` : undefined}>
      {mine.length ? (
        <Section footer="Games involving these teams are pinned to the top of Scores.">
          {mine.map((t) => (
            <TeamRow key={t.id} team={t} tab="teams" back="My Teams" />
          ))}
        </Section>
      ) : (
        <Empty
          icon={<Star />}
          title="No Teams Yet"
          message="Find a team and tap the star to follow it. Its games will show first in Scores."
          action={{ label: 'Search Teams', onClick: () => navigate('/search') }}
        />
      )}
    </Page>
  )
}

// Survives leaving the screen, so coming back from a team keeps the search.
let lastQuery = ''
const MOST_PLAYERS = 20

export function SearchPage() {
  const [query, setQueryState] = useState(lastQuery)
  const setQuery = (q: string) => setQueryState((lastQuery = q))
  const deferred = useDeferredValue(query)
  const favorites = useFavorites()
  const input = useRef<HTMLInputElement>(null)

  // Opening Search from the tab bar is a request to type (skipped on touch, where it'd pop the keyboard).
  useEffect(() => {
    if (!lastQuery && window.matchMedia('(hover: hover)').matches) input.current?.focus()
  }, [])

  const term = deferred.trim()
  // A big file, so wait until there's something to look for.
  const { data: feed, error } = useResource(term ? 'players' : null, playerFeed)
  const found = useMemo(() => (term ? find(term, feed?.players) : { teams, players: [], pages: [] }), [term, feed])
  const nothing = !found.teams.length && !found.players.length && !found.pages.length

  return (
    <Page title="Search" large>
      <div className="search">
        <Search className="search-icon" />
        <input
          ref={input}
          type="search"
          placeholder="Teams, players and pages"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          autoCorrect="off"
          autoCapitalize="off"
          spellCheck={false}
          enterKeyHint="search"
          aria-label="Search teams, players and pages"
        />
        {query && (
          <button className="search-clear" onClick={() => setQuery('')} aria-label="Clear search">
            <ClearCircle />
          </button>
        )}
      </div>

      {found.teams.length > 0 && (
        <Section header={term ? 'Teams' : 'All Teams'}>
          {found.teams.map((t) => (
            <TeamRow key={t.id} team={t} starred={favorites.has(t.id)} tab="search" back="Search" />
          ))}
        </Section>
      )}
      {found.players.length > 0 && (
        <Section header="Players" footer={found.players.length > MOST_PLAYERS ? `Showing ${MOST_PLAYERS} of ${found.players.length.toLocaleString()}. Type more to narrow it down.` : undefined}>
          {found.players.slice(0, MOST_PLAYERS).map((p) => (
            <Row key={p.id} to={`/search/player/${p.id}`} state={{ back: 'Search' }} inset={60}>
              <TeamLogo id={p.team} size={30} />
              <span className="stack">
                <span className="title">{p.name}</span>
                <span className="subtitle">{[teamsById.get(p.team)?.name, p.year, p.role].filter(Boolean).join(' · ')}</span>
              </span>
            </Row>
          ))}
        </Section>
      )}
      {found.pages.length > 0 && (
        <Section header="Pages">
          {found.pages.map((p) => <Row key={p.to} to={p.to}><span className="title">{p.title}</span></Row>)}
        </Section>
      )}
      {term && !feed && !error && <p className="quiet">Loading players…</p>}
      {nothing && (feed || error) && (
        <Empty icon={<Search />} title={`No Results for “${term}”`} message="Check the spelling or try a new search." />
      )}
    </Page>
  )
}

function TeamRow({ team, starred, tab, back }: { team: TeamInfo; starred?: boolean; tab: string; back: string }) {
  const { school, mascot } = splitName(team)
  return (
    <Row to={`/${tab}/team/${team.id}`} state={{ back }} inset={60}>
      <TeamLogo id={team.id} size={30} />
      <span className="team-line">
        <span className="title">{school}</span>
        <span className="secondary">{mascot}</span>
      </span>
      {starred && <Star filled className="star-mark" />}
    </Row>
  )
}
