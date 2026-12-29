import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronDown, ClearCircle, Filter, People, Search, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { usePageTitle } from '../components/Page'
import { CardSkeleton, RowsSkeleton } from '../components/Skeleton'
import { Empty, Sheet, TeamLogo } from '../components/ui'
import { teamsById } from '../lib/directory'
import { longDate } from '../lib/format'
import { useResource } from '../lib/hooks'
import {
  conferenceName, DEFAULT_SEARCH, formatStat, MINUTES, playerFeed, readSearch, searchPlayers, STATS, throughDate, thumbnailURL, writeSearch,
  type PlayerFeed, type PlayerSearch, type PlayerStats, type Rule, type StatKey,
} from '../lib/players'

const MENU: { name: string; stats: StatKey[] }[] = [
  { name: 'Per game', stats: ['ppg', 'rpg', 'apg', 'mpg'] },
  { name: 'Impact', stats: ['bpm', 'obpm', 'dbpm', 'ortg'] },
  { name: 'Scoring', stats: ['usg', 'ts', 'efg', 'three', 'tries', 'rim', 'ft'] },
  { name: 'Playmaking', stats: ['ast', 'to'] },
  { name: 'Rebounding & defense', stats: ['orb', 'drb', 'stl', 'blk'] },
  { name: 'Size', stats: ['height'] },
]

const min = (key: StatKey, value: number): Rule => ({ key, op: 'min', value })
const max = (key: StatKey, value: number): Rule => ({ key, op: 'max', value })
/** Ready-made lists, which can then be adjusted. */
const LISTS: { name: string; rules: Rule[]; sort: StatKey }[] = [
  { name: 'Go-to scorers', rules: [min('usg', 28), min('ts', 58)], sort: 'ppg' },
  { name: 'Shooters', rules: [min('three', 40), min('tries', 4)], sort: 'three' },
  { name: 'Playmakers', rules: [min('ast', 28), max('to', 15)], sort: 'ast' },
  { name: 'Two-way players', rules: [min('obpm', 3), min('dbpm', 3)], sort: 'bpm' },
  { name: 'Rim protectors', rules: [min('blk', 7)], sort: 'blk' },
  { name: 'Rebounders', rules: [min('orb', 10), min('drb', 20)], sort: 'drb' },
  { name: 'Stretch bigs', rules: [min('height', 81), min('three', 36)], sort: 'three' },
]
const ROLES = [['Guard', 'Guards'], ['Forward', 'Forwards'], ['Center', 'Centers']]
const YEARS = [['Fr', 'Freshmen'], ['So', 'Sophomores'], ['Jr', 'Juniors'], ['Sr', 'Seniors']]
/** Fill the row when fewer stats than this are in play. Phones show the first three. */
const FILL: StatKey[] = ['ppg', 'bpm', 'usg', 'ts', 'rpg', 'apg']
const COLUMNS = 6
const PAGE = 25

type Update = (change: Partial<PlayerSearch>) => void

const plural = (pairs: string[][], value: string) => pairs.find(([v]) => v === value)?.[1]
const conferenceLabel = (id: string) => (id === 'power' ? 'High majors' : id === 'other' ? 'Mid-majors' : conferenceName(id))
const listFor = (rules: Rule[]) => LISTS.find((l) => JSON.stringify(l.rules) === JSON.stringify(rules))
/** "28%", "6'9"", "15". */
const shortValue = (key: StatKey, v: number) => (key === 'height' || STATS[key].signed ? formatStat(key, v) : `${v}${STATS[key].percent ? '%' : ''}`)

// Survives opening a player and coming back.
let lastShown = PAGE

/** Finds players by any mix of stats. */
export function PlayersPage() {
  const { data: feed, error, reload } = useResource('players', playerFeed)
  const [search, setSearch] = useSearchAddress()
  const [shown, setShownState] = useState(lastShown)
  const [filtering, setFiltering] = useState(false)
  const closeFilters = useCallback(() => setFiltering(false), [])
  const setShown = (n: number) => setShownState((lastShown = n))
  const update: Update = (change) => {
    setSearch({ ...search, ...change })
    setShown(PAGE)
  }
  usePageTitle('Players')

  // Lets the sliders move freely while the list catches up.
  const settled = useDeferredValue(search)
  const found = useMemo(() => (feed ? searchPlayers(feed, settled) : []), [feed, settled])

  if (!feed) {
    return (
      <div className="content finder">
        <aside className="finder-side">{!error && <CardSkeleton height={420} />}</aside>
        <div className="finder-main">
          <h1 className="finder-title">Players</h1>
          {error ? (
            <Empty icon={<WifiSlash />} title="Couldn't Load Players" message="Player stats aren't available right now." action={{ label: 'Retry', onClick: reload }} />
          ) : (
            <div className="finder-loading"><RowsSkeleton rows={PAGE} height={60} /></div>
          )}
        </div>
      </div>
    )
  }

  const count = `${found.length.toLocaleString()} ${found.length === 1 ? 'player' : 'players'}`
  return (
    <div className="content finder">
      <aside className="finder-side" aria-label="Filters">
        <Filters feed={feed} search={search} update={update} />
      </aside>
      <div className="finder-main">
        <Heading search={search} count={found.length} update={update} />
        <Chips search={search} update={update} onFilter={() => setFiltering(true)} />
        {found.length ? (
          <List feed={feed} players={found.slice(0, shown)} search={settled} update={update} />
        ) : (
          <Empty icon={<People />} title="No Players" message="No one fits all of these filters. Try loosening one." />
        )}
        {found.length > shown && <button className="finder-more" onClick={() => setShown(shown + PAGE)}>Show more</button>}
        <p className="torvik-credit">
          Games between D-I teams through {longDate(throughDate(feed))}. Gray numbers come from too few attempts to count, so they can't pass a filter.
          Worked out from ESPN box scores via <a href="https://github.com/sportsdataverse/sportsdataverse-data" target="_blank" rel="noreferrer">SportsDataverse</a>.
          Box plus/minus is our own estimate, using Bart Torvik's team ratings.
        </p>
      </div>
      <Sheet open={filtering} onClose={closeFilters} label="Filters">
        <div className="finder-sheet">
          <Filters feed={feed} search={search} update={update} />
          <div className="finder-foot"><button className="finder-done" onClick={closeFilters}>Show {count}</button></div>
        </div>
      </Sheet>
    </div>
  )
}

/** Keeps the filters in the address, so a list can be shared and survives a reload. */
function useSearchAddress(): [PlayerSearch, (s: PlayerSearch) => void] {
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState(() => readSearch(params))
  const address = params.toString()
  const written = useRef(address)

  // The address changed from outside: a link, or tapping the Players tab to start over.
  useEffect(() => {
    if (address === written.current) return
    written.current = address
    setSearch(readSearch(new URLSearchParams(address)))
  }, [address])

  // Wait for a pause, since a dragged slider changes many times a second and Safari limits address changes.
  useEffect(() => {
    const next = writeSearch(search).toString()
    if (next === written.current) return
    const timer = setTimeout(() => {
      written.current = next
      setParams(next, { replace: true, preventScrollReset: true })
    }, 250)
    return () => clearTimeout(timer)
  }, [search]) // eslint-disable-line react-hooks/exhaustive-deps

  return [search, setSearch]
}

/** The page's title says what the list is: "44 go-to scorers". Tapping it switches lists. */
function Heading({ search, count, update }: { search: PlayerSearch; count: number; update: Update }) {
  const [typing, setTyping] = useState(false)
  const list = listFor(search.rules)
  const kind = list?.name ?? plural(ROLES, search.role) ?? plural(YEARS, search.year) ?? 'Players'
  const noun = count === 1 ? kind.replace(/men$/, 'man').replace(/s$/, '') : kind
  const open = typing || !!search.query
  return (
    <>
      <div className="finder-head">
        <h1 className="finder-title" aria-live="polite">
          {count.toLocaleString()} {noun.toLowerCase()} <ChevronDown />
          <select
            aria-label="Choose a list"
            value={list?.name ?? ''}
            onChange={(e) => {
              const next = LISTS.find((l) => l.name === e.target.value)
              update({ rules: next?.rules ?? [], sort: next?.sort ?? DEFAULT_SEARCH.sort, flip: false })
            }}
          >
            <option value="">{search.rules.length && !list ? 'Your filters' : 'All players'}</option>
            {LISTS.map((l) => <option key={l.name}>{l.name}</option>)}
          </select>
        </h1>
        <button
          className="finder-search"
          aria-label="Search by name"
          aria-expanded={open}
          onClick={() => {
            setTyping(!open)
            if (open) update({ query: '' })
          }}
        >
          <Search />
        </button>
      </div>
      <div className="finder-sort">
        <label>
          Sorted by <b>{STATS[search.sort].label.toLowerCase().replace(/bpm/, 'BPM')}</b> <ChevronDown />
          <select aria-label="Sort by" value={search.sort} onChange={(e) => update({ sort: e.target.value as StatKey, flip: false })}>
            <StatOptions />
          </select>
        </label>
        <Link to="/players/compare" state={{ back: 'Players' }}>Compare two</Link>
      </div>
      {open && (
        <div className="search">
          <Search className="search-icon" />
          <input autoFocus={typing} type="search" placeholder="Player or team" value={search.query} onChange={(e) => update({ query: e.target.value })} autoCorrect="off" spellCheck={false} enterKeyHint="search" aria-label="Search players" />
          {search.query && (
            <button className="search-clear" onClick={() => update({ query: '' })} aria-label="Clear search">
              <ClearCircle />
            </button>
          )}
        </div>
      )}
    </>
  )
}

/** The filters in use, each removable, or ready-made lists to start from. */
function Chips({ search, update, onFilter }: { search: PlayerSearch; update: Update; onFilter: () => void }) {
  const { rules, role, year, conf, minutes } = search
  const chips = [
    ...rules.map((r, i) => ({
      label: `${STATS[r.key].label} ${shortValue(r.key, r.value)}${r.op === 'min' ? '+' : ' or less'}`,
      clear: { rules: rules.filter((_, j) => j !== i) },
    })),
    ...(role ? [{ label: plural(ROLES, role) ?? role, clear: { role: '' } }] : []),
    ...(year ? [{ label: plural(YEARS, year) ?? year, clear: { year: '' } }] : []),
    ...(conf ? [{ label: conferenceLabel(conf), clear: { conf: '' } }] : []),
    ...(minutes !== DEFAULT_SEARCH.minutes ? [{ label: `${minutes}%+ of minutes`, clear: { minutes: DEFAULT_SEARCH.minutes } }] : []),
  ]
  return (
    <div className="finder-chips">
      <button className="chip finder-open" onClick={onFilter}><Filter /> Filters</button>
      {chips.length
        ? chips.map((c) => (
          <button key={c.label} className="chip on" onClick={() => update(c.clear)} aria-label={`Remove ${c.label}`}>{c.label} <i aria-hidden>✕</i></button>
        ))
        : LISTS.map((l) => (
          <button key={l.name} className="chip" onClick={() => update({ rules: l.rules, sort: l.sort, flip: false })}>{l.name}</button>
        ))}
    </div>
  )
}

const StatOptions = () => MENU.map((g) => (
  <optgroup key={g.name} label={g.name}>
    {g.stats.map((key) => <option key={key} value={key}>{STATS[key].label}</option>)}
  </optgroup>
))

function Filters({ feed, search, update }: { feed: PlayerFeed; search: PlayerSearch; update: Update }) {
  const conferences = useMemo(
    () => [...new Set(feed.players.map((p) => p.conf))].filter(Boolean).map((c) => [c, conferenceName(c)]).sort((a, b) => a[1].localeCompare(b[1])),
    [feed],
  )
  const { rules } = search
  const add = (key: StatKey) => {
    // Start where the better quarter of players begins.
    const { low } = STATS[key]
    update({ rules: [...rules, { key, op: low ? 'max' : 'min', value: round(feed.quantile(key, low ? 0.25 : 0.75), scale(feed, key).step) }] })
  }
  const active = writeSearch({ ...search, sort: DEFAULT_SEARCH.sort, flip: false }).size > 0

  return (
    <div className="filters">
      <div className="filters-head">
        <h2>Filters</h2>
        {active && <button onClick={() => update(DEFAULT_SEARCH)}>Clear all</button>}
      </div>
      <Choice label="Position" options={ROLES} value={search.role} onChange={(role) => update({ role })} />
      <Choice label="Class" options={YEARS} value={search.year} onChange={(year) => update({ year })} />
      <Choice label="Playing time" options={MINUTES.map((m) => [String(m), `${m}%+`])} value={String(search.minutes)} onChange={(m) => update({ minutes: Number(m) || DEFAULT_SEARCH.minutes })} />
      <h3>Conference</h3>
      <label className="filter-select">
        <span>{search.conf ? conferenceLabel(search.conf) : 'All conferences'}</span> <ChevronDown />
        <select aria-label="Conference" value={search.conf} onChange={(e) => update({ conf: e.target.value })}>
          <option value="">All conferences</option>
          <option value="power">High majors</option>
          <option value="other">Mid-majors</option>
          {conferences.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select>
      </label>
      {rules.map((rule, i) => (
        <StatFilter
          key={`${rule.key}-${i}`}
          feed={feed}
          rule={rule}
          onChange={(r) => update({ rules: rules.map((x, j) => (j === i ? r : x)) })}
          onRemove={() => update({ rules: rules.filter((_, j) => j !== i) })}
        />
      ))}
      <label className="filter-add">
        + Add {rules.length ? 'another' : 'a'} stat
        <select aria-label="Add a stat filter" value="" onChange={(e) => add(e.target.value as StatKey)}>
          <option value="" disabled>Choose a stat</option>
          <StatOptions />
        </select>
      </label>
    </div>
  )
}

function Choice({ label, options, value, onChange }: { label: string; options: string[][]; value: string; onChange: (v: string) => void }) {
  return (
    <div role="group" aria-label={label}>
      <h3>{label}</h3>
      <div className="filter-choices">
        {options.map(([v, text]) => (
          <button key={v} className={`chip ${v === value ? 'on' : ''}`} aria-pressed={v === value} onClick={() => onChange(v === value ? '' : v)}>{text}</button>
        ))}
      </div>
    </div>
  )
}

const round = (v: number, step: number) => Number((Math.round(v / step) * step).toFixed(1))

/** Slider ends, leaving out the most extreme players so the useful part isn't squeezed. */
function scale(feed: PlayerFeed, key: StatKey) {
  const [low, high] = [feed.quantile(key, 0.01), feed.quantile(key, 0.99)]
  const step = key === 'height' || high - low > 40 ? 1 : high - low > 15 ? 0.5 : 0.1
  return { from: Math.floor(low), to: Math.ceil(high), step }
}

/** A limit on one stat. The bars show how many players have each value, so it's clear what a cutoff keeps. */
function StatFilter({ feed, rule, onChange, onRemove }: { feed: PlayerFeed; rule: Rule; onChange: (r: Rule) => void; onRemove: () => void }) {
  const { key, op, value } = rule
  const { label, about, percent } = STATS[key]
  const { from, to, step } = scale(feed, key)
  const bars = useMemo(() => {
    const bins = new Array<number>(key === 'height' ? to - from + 1 : 32).fill(0)
    for (const v of feed.ranked(key)) bins[Math.min(bins.length - 1, Math.max(0, Math.floor(((v - from) / (to - from)) * bins.length)))]++
    const tallest = Math.max(...bins)
    return bins.map((n) => n / tallest)
  }, [feed, key, from, to])
  const at = Math.min(1, Math.max(0, (value - from) / (to - from)))
  // What's being typed, which may not be a number yet.
  const [typed, setTyped] = useState<string | null>(null)

  return (
    <div className="stat-filter" role="group" aria-label={label}>
      <div className="stat-filter-head">
        <h3 title={about}>{label}</h3>
        {key === 'height' ? <output>{formatStat(key, value)}</output> : (
          <span className="stat-filter-value">
            <input
              inputMode={STATS[key].signed ? 'text' : 'decimal'}
              value={typed ?? String(value)}
              onChange={(e) => {
                setTyped(e.target.value)
                if (e.target.value.trim() && Number.isFinite(Number(e.target.value))) onChange({ ...rule, value: Number(e.target.value) })
              }}
              onBlur={() => setTyped(null)}
              aria-label={`${label} value`}
              style={{ width: `${Math.max(2, (typed ?? String(value)).length) + 0.6}ch` }}
            />
            {percent && '%'}
          </span>
        )}
        <button className="stat-filter-op" onClick={() => onChange({ ...rule, op: op === 'min' ? 'max' : 'min' })} title="Switch between more and less">
          {op === 'min' ? 'or more' : 'or less'}
        </button>
        <button className="stat-filter-remove" onClick={onRemove} aria-label={`Remove ${label} filter`}><ClearCircle /></button>
      </div>
      <div className="stat-filter-bars" aria-hidden>
        {bars.map((height, i) => {
          const middle = (i + 0.5) / bars.length
          return <i key={i} className={(op === 'min' ? middle >= at : middle <= at) ? 'in' : ''} style={{ height: `${Math.max(3, height * 100)}%` }} />
        })}
      </div>
      <input
        className={op}
        type="range"
        min={from}
        max={to}
        step={step}
        value={value}
        onChange={(e) => onChange({ ...rule, value: Number(e.target.value) })}
        style={{ '--at': `${at * 100}%` } as CSSProperties}
        aria-label={label}
        aria-valuetext={`${shortValue(key, value)} ${op === 'min' ? 'or more' : 'or less'}`}
      />
    </div>
  )
}

function List({ feed, players, search, update }: { feed: PlayerFeed; players: PlayerStats[]; search: PlayerSearch; update: Update }) {
  // Only the stats being asked about, starting with the one it's sorted by.
  const columns = [...new Set([search.sort, ...search.rules.map((r) => r.key), ...FILL])].slice(0, COLUMNS)
  const ascending = !!STATS[search.sort].low !== search.flip
  return (
    <table className="finder-list">
      <thead>
        <tr>
          <th scope="col"><span className="sr-only">Player</span></th>
          {columns.map((key) => {
            const on = key === search.sort
            return (
              <th key={key} scope="col" aria-sort={on ? (ascending ? 'ascending' : 'descending') : undefined}>
                <button title={STATS[key].about} aria-label={`Sort by ${STATS[key].label}`} onClick={() => update({ sort: key, flip: on && !search.flip })}>
                  {STATS[key].short}{on && (ascending ? ' ↑' : ' ↓')}
                </button>
              </th>
            )
          })}
        </tr>
      </thead>
      <tbody>
        {players.map((p) => (
          <tr key={p.id}>
            <th scope="row">
              <Link to={`/players/player/${p.id}`} state={{ back: 'Players' }}>
                <Face player={p} />
                <span className="finder-name">
                  <b>{p.name}</b>
                  <small>{[teamsById.get(p.team)?.name, p.year, p.role[0]].filter(Boolean).join(' · ')}</small>
                </span>
              </Link>
            </th>
            {columns.map((key) => (
              <td key={key} className={feed.percentile(p, key) == null ? 'unranked' : undefined}>{formatStat(key, p.values[key])}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** A player's photo, or their team's logo when ESPN has none. */
function Face({ player }: { player: PlayerStats }) {
  const [failed, setFailed] = useState(false)
  return (
    <span className="face">
      {failed ? <TeamLogo id={player.team} size={28} /> : <img src={thumbnailURL(player)} alt="" loading="lazy" decoding="async" onError={() => setFailed(true)} />}
    </span>
  )
}
