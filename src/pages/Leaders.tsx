import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ChevronUpDown, ClearCircle, People, Search, WifiSlash } from '../components/icons'
import { Page } from '../components/Page'
import { Empty, Menu, Row, Section, Spinner, TeamLogo } from '../components/ui'
import { teamsById } from '../lib/directory'
import { longDate } from '../lib/format'
import { useResource, useStored } from '../lib/hooks'
import { conferenceName, formatStat, playerFeed, POSITIONS, REGULAR, STATS, throughDate, tier, type PlayerStats, type StatKey } from '../lib/players'

const STAT_ITEMS = (Object.keys(STATS) as StatKey[]).map((key) => ({ value: key, label: STATS[key].label }))
const POSITION_ITEMS = [{ value: 'all', label: 'All positions' }, ...Object.keys(POSITIONS).map((p) => ({ value: p, label: p }))]
const MINUTES = [
  { value: REGULAR, label: `${REGULAR}%+ of minutes` },
  { value: 50, label: '50%+ of minutes' },
  { value: 70, label: '70%+ of minutes' },
]
const PAGE = 50
/** Shown beside the chosen stat when there's room. */
const EXTRAS: StatKey[] = ['bpm', 'ppg', 'usg', 'ts']

// Survives opening a player and coming back.
let lastQuery = ''
let lastShown = PAGE

export function Leaders({ switcher }: { switcher: ReactNode }) {
  const [stored, setStat] = useStored<StatKey>('leaders-stat', 'bpm')
  const [storedConference, setConference] = useStored('leaders-conference', 'all')
  const [position, setPosition] = useStored('leaders-position', 'all')
  const [minutes, setMinutes] = useStored('leaders-minutes', 50)
  const [query, setQueryState] = useState(lastQuery)
  const [shown, setShownState] = useState(lastShown)
  const setShown = (n: number) => setShownState((lastShown = n))
  const setQuery = (q: string) => {
    setQueryState((lastQuery = q))
    setShown(PAGE)
  }
  const { data: feed, error, reload } = useResource('players', playerFeed)
  const stat: StatKey = stored in STATS ? stored : 'bpm'

  const conferences = useMemo(
    () => [
      { value: 'all', label: 'All conferences' },
      ...[...new Set(feed?.players.map((p) => p.conf))].map((c) => ({ value: c, label: conferenceName(c) })).sort((a, b) => a.label.localeCompare(b.label)),
    ],
    [feed],
  )

  const conference = conferences.some((c) => c.value === storedConference) ? storedConference : 'all'

  // Ranks are worked out before the name search, so finding a player shows the real place.
  const ranked = useMemo(() => {
    if (!feed) return []
    const role = POSITIONS[position]
    const sign = STATS[stat].low ? 1 : -1
    return feed.players
      .filter((p) => p.minPct >= minutes && (conference === 'all' || p.conf === conference) && (!role || p.role === role) && feed.percentile(p, stat) != null)
      .sort((a, b) => sign * (a.values[stat]! - b.values[stat]!) || b.minPct - a.minPct)
      .map((p, i) => ({ p, rank: i + 1 }))
  }, [feed, stat, conference, position, minutes])

  const term = query.trim().toLowerCase()
  const matches = term ? ranked.filter(({ p }) => `${p.name} ${teamsById.get(p.team)?.full ?? ''}`.toLowerCase().includes(term)) : ranked
  const pick = <T,>(set: (v: T) => void) => (v: T) => {
    set(v)
    setShown(PAGE)
  }
  const label = (items: { value: string | number; label: string }[], value: string | number) => items.find((i) => i.value === value)?.label ?? items[0].label
  const extras = EXTRAS.filter((k) => k !== stat)

  return (
    <Page title="Players" subtitle={feed ? `Games through ${longDate(throughDate(feed))}` : ' '} large>
      {switcher}
      {feed ? (
        <>
          <div className="controls leader-controls">
            <Menu items={STAT_ITEMS} value={stat} onChange={pick(setStat)} label="Stat" className="glass glass-pill" align="start">
              {STATS[stat].label}
              <ChevronUpDown className="updown" />
            </Menu>
            <Menu items={POSITION_ITEMS} value={position} onChange={pick(setPosition)} label="Position" className="glass glass-pill" align="start">
              {label(POSITION_ITEMS, position)}
              <ChevronUpDown className="updown" />
            </Menu>
            <Menu items={conferences} value={conference} onChange={pick(setConference)} label="Conference" className="glass glass-pill" align="start">
              {label(conferences, conference)}
              <ChevronUpDown className="updown" />
            </Menu>
            <Menu items={MINUTES} value={minutes} onChange={pick(setMinutes)} label="Minimum minutes" className="glass glass-pill" align="start">
              {label(MINUTES, minutes)}
              <ChevronUpDown className="updown" />
            </Menu>
            <Link to="/rankings/compare" state={{ back: 'Players' }} className="glass glass-pill prominent compare-link">Compare</Link>
          </div>
          <div className="search">
            <Search className="search-icon" />
            <input type="search" placeholder="Player or team" value={query} onChange={(e) => setQuery(e.target.value)} autoCorrect="off" spellCheck={false} enterKeyHint="search" aria-label="Search players" />
            {query && (
              <button className="search-clear" onClick={() => setQuery('')} aria-label="Clear search">
                <ClearCircle />
              </button>
            )}
          </div>
          <p className="trank-hint leader-about">{STATS[stat].about}.</p>
          {matches.length ? (
            <Section plain>
              <div className="row trank-row leader-row trank-head" aria-hidden>
                <span className="rank-number">#</span>
                <span className="trank-team">Player</span>
                {extras.map((k) => <span key={k} className="trank-num leader-extra">{STATS[k].short}</span>)}
                <span className="trank-num leader-main">{STATS[stat].short}</span>
              </div>
              {matches.slice(0, shown).map(({ p, rank }) => (
                <LeaderRow key={p.id} p={p} rank={rank} stat={stat} extras={extras} pct={feed.percentile(p, stat)} />
              ))}
            </Section>
          ) : (
            <Empty icon={<People />} title="No Players" message="No one fits these filters." />
          )}
          {matches.length > shown && (
            <button className="prominent-button" onClick={() => setShown(shown + PAGE)}>
              Show more
            </button>
          )}
          <p className="torvik-credit">
            The number under each value is its percentile among D-I players with at least {REGULAR}% of their team's minutes. Worked out from ESPN box scores
            via <a href="https://github.com/sportsdataverse/sportsdataverse-data" target="_blank" rel="noreferrer">SportsDataverse</a>, for games between D-I
            teams. Box plus/minus is our own estimate, using Bart Torvik's team ratings.
          </p>
        </>
      ) : error ? (
        <Empty icon={<WifiSlash />} title="Couldn't Load Players" message="Player stats aren't available right now." action={{ label: 'Retry', onClick: reload }} />
      ) : (
        <Spinner block />
      )}
    </Page>
  )
}

function LeaderRow({ p, rank, stat, extras, pct }: { p: PlayerStats; rank: number; stat: StatKey; extras: StatKey[]; pct: number | null }) {
  return (
    <Row to={`/rankings/player/${p.id}`} state={{ back: 'Players' }} className="trank-row leader-row">
      <span className="rank-number"><span className="sr-only">Rank </span>{rank}</span>
      <TeamLogo id={p.team} size={28} />
      <span className="trank-team stack">
        <span className="title">{p.name}</span>
        <span className="subtitle">{[teamsById.get(p.team)?.abbr, p.year, p.role].filter(Boolean).join(' · ')}</span>
      </span>
      {extras.map((k) => <span key={k} className="trank-num leader-extra"><span className="sr-only">{STATS[k].label}: </span>{formatStat(k, p.values[k])}</span>)}
      <span className="trank-num leader-main">
        <span className="sr-only">{STATS[stat].label}: </span>
        <b>{formatStat(stat, p.values[stat])}</b>
        {pct != null && <small className={`pct ${tier(pct, stat)}`}><span className="sr-only">percentile </span>{pct}</small>}
      </span>
    </Row>
  )
}
