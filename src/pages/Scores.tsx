import { useEffect, useMemo, useState } from 'react'
import { MonthCalendar } from '../components/DatePicker'
import { GameList } from '../components/GameList'
import { Basketball, Calendar, ChevronDown, ChevronLeft, ChevronRight, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { SlateSkeleton } from '../components/Skeleton'
import { Disclaimer, Empty, GlassButton, Sheet } from '../components/ui'
import { useAddress, useSavedChoice } from '../lib/address'
import { conferenceItems } from '../lib/directory'
import { ALL_DIVISION_I, lines, NCAA_TOURNAMENT, refreshDelay, scoreboard, type Game } from '../lib/espn'
import { fromYMD, todayYMD, ymd } from '../lib/format'
import { prefetch, useFavorites, useResource, useStored } from '../lib/hooks'
import { modelFeed, projectionFor } from '../lib/model'

const GROUPS = [
  { value: ALL_DIVISION_I, label: 'All conferences' },
  { value: NCAA_TOURNAMENT, label: 'NCAA Tournament' },
  ...conferenceItems,
]
const FILTERS = [
  { value: 'all', label: 'All' },
  { value: 'top25', label: 'Top 25' },
] as const
const GROUP_IDS = GROUPS.map((g) => g.value)
const FILTER_IDS = FILTERS.map((f) => f.value)

const STATE_ORDER = { live: 0, pre: 1, final: 2, off: 3 }

const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'short', day: 'numeric' })

// The season's game days, kept across visits so stepping between days works immediately.
let knownCalendar: string[] = []
// How many games the last day had, so the page keeps about the same height while another loads.
let lastCount = 40

export function ScoresPage() {
  const [params, setAddress] = useAddress()
  const requested = params.get('d')
  // One saved choice used to cover both of these; it still counts for browsers that have it.
  const [legacyView] = useStored('view', ALL_DIVISION_I)
  const [filter, setFilter] = useSavedChoice('show', 'score-filter', FILTER_IDS, legacyView)
  const [group, setGroup] = useSavedChoice('conf', 'score-group', GROUP_IDS, legacyView)
  useEffect(() => { document.title = 'Scoreboard · CBB Scores' }, [])
  const [picking, setPicking] = useState(false)
  const favorites = useFavorites()
  const { data: predictions, error: predictionError } = useResource('model', modelFeed, () => 15 * 60_000)

  const { data, error, reload } = useResource(
    `scores|${requested ?? '-'}|${group}`,
    () => scoreboard(requested, group),
    (b) => refreshDelay(b.games),
  )

  // The scoreboard loses its odds at tip-off, so games under way or over get theirs separately.
  const missingLines = data?.day != null && data.games.some((g) => (g.state === 'live' || g.state === 'final') && !g.odds)
  const unfinished = data?.games.some((g) => g.state === 'pre' || g.state === 'live')
  const { data: started } = useResource(
    missingLines ? `lines|${data.day}|${group}` : null,
    () => lines(data!.day!, group),
    () => (unfinished ? 5 * 60_000 : null),
  )
  const games = useMemo(
    () => (data?.games ?? []).map((g) => (g.odds || !started?.[g.id] ? g : { ...g, odds: started[g.id] })),
    [data, started],
  )

  if (data?.calendar.length) knownCalendar = data.calendar
  const selected = requested ?? data?.day ?? null
  const setDay = (d: string) => setAddress({ d })
  // Pointing at a day starts loading it, so it's often ready by the click.
  const warm = (d: string | null) => d && d !== selected && prefetch(`scores|${d}|${group}`, () => scoreboard(d, group))

  // Previous/next game day; plain calendar days when the season calendar isn't known.
  const dayFrom = (dir: -1 | 1) => {
    if (!selected) return null
    const days = [...new Set([...knownCalendar, selected])].sort()
    const i = days.indexOf(selected) + dir
    if (knownCalendar.length && i >= 0 && i < days.length) return days[i]
    const d = fromYMD(selected)
    return d && ymd(new Date(d.getFullYear(), d.getMonth(), d.getDate() + dir))
  }
  const step = (dir: -1 | 1) => {
    const d = dayFrom(dir)
    if (d) setDay(d)
  }

  const visible = useMemo(() => {
    const sorted = [...games].sort(
      (a, b) => STATE_ORDER[a.state] - STATE_ORDER[b.state]
        // A game with no start time set is dated midnight, but belongs after the ones with times.
        || (a.state === 'pre' ? Number(b.timeValid) - Number(a.timeValid) : 0)
        || (a.date?.getTime() ?? 0) - (b.date?.getTime() ?? 0),
    )
    if (filter === 'top25') return sorted.filter((g) => g.away.rank != null || g.home.rank != null)
    return sorted
  }, [games, filter])

  if (visible.length) lastCount = visible.length
  const mine = visible.filter((g) => favorites.has(g.away.id) || favorites.has(g.home.id))
  const rest = visible.filter((g) => !mine.includes(g))
  // Keep the columns while predictions load, and drop them on days that have none.
  const ours = (!predictions && !predictionError) || visible.some((g) => projectionFor(g, g.home.id, predictions))
  const hasLines = visible.some((g) => g.odds?.spread != null)
  const list = (games: Game[]) => <GameList games={games} back="Scoreboard" predictions={predictions} ours={ours} lines={hasLines} />

  const date = selected ? fromYMD(selected) : null
  const isToday = selected === todayYMD()
  const dateLabel = date ? `${isToday ? 'Today · ' : ''}${dayFmt.format(date)}` : 'Choose a date'
  const week = Array.from({ length: 7 }, (_, i) => {
    const center = date ?? fromYMD(todayYMD())!
    return new Date(center.getFullYear(), center.getMonth(), center.getDate() + i - 3)
  })
  const count = error ? 'Scores unavailable' : data ? `${visible.length} ${visible.length === 1 ? 'game' : 'games'}` : 'Loading scores'

  return (
    <div className="content scoreboard">
      <div className="scoreboard-heading">
        <div>
          <h1>Scoreboard</h1>
          <p>{dateLabel} · <span aria-live="polite">{count}</span></p>
        </div>
        <div className="scoreboard-date">
          {selected && !isToday && (
            <button className="today-button" onClick={() => setDay(todayYMD())}>Today</button>
          )}
          <GlassButton label="Go to date" onClick={() => setPicking(true)}>
            <Calendar />
          </GlassButton>
        </div>
      </div>
      <div className="date-strip" role="group" aria-label="Choose game day">
        <button className="date-step" onPointerEnter={() => warm(dayFrom(-1))} onClick={() => step(-1)} disabled={!selected} aria-label="Previous game day">
          <ChevronLeft />
        </button>
        {week.map((d) => (
          <button
            key={ymd(d)}
            className={`date-day ${ymd(d) === selected ? 'selected' : ''}`}
            onPointerEnter={() => warm(ymd(d))}
            onClick={() => setDay(ymd(d))}
            aria-pressed={ymd(d) === selected}
            aria-label={d.toDateString()}
          >
            <span>{ymd(d) === todayYMD() ? 'Today' : d.toLocaleDateString(undefined, { weekday: 'short' })}</span><strong>{d.getDate()}</strong>
          </button>
        ))}
        <button className="date-step" onPointerEnter={() => warm(dayFrom(1))} onClick={() => step(1)} disabled={!selected} aria-label="Next game day">
          <ChevronRight />
        </button>
        {/* Phones have no heading, so this shows the month and opens the calendar. */}
        <button className="date-day date-month" onClick={() => setPicking(true)} aria-label="Go to date">
          <span>{(date ?? fromYMD(todayYMD())!).toLocaleDateString(undefined, { month: 'short' })}</span><Calendar />
        </button>
      </div>
      <div className="chip-row" role="group" aria-label="Filter games">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            className="chip"
            aria-pressed={filter === f.value}
            onClick={() => setFilter(f.value)}
          >
            {f.label}
          </button>
        ))}
        <label className={`chip ${group === ALL_DIVISION_I ? '' : 'on'}`}>
          {group === ALL_DIVISION_I ? 'Conference' : GROUPS.find((g) => g.value === group)?.label} <ChevronDown />
          <select aria-label="Conference or tournament" value={group} onChange={(e) => setGroup(e.target.value)}>
            {GROUPS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
          </select>
        </label>
      </div>
      {error ? (
        <Empty
          icon={<WifiSlash />}
          title="Couldn't Load Scores"
          message="Check your connection and try again."
          action={{ label: 'Retry', onClick: reload }}
        />
      ) : !data ? (
        <SlateSkeleton games={lastCount} />
      ) : visible.length === 0 ? (
        <Empty
          icon={<Basketball />}
          title="No Games"
          message={filter === 'top25' ? 'No Top 25 teams play on this day.' : 'No games on this day.'}
        />
      ) : (
        <>
          {mine.length > 0 && (
            <section className="scoreboard-group">
              <h2>My Teams</h2>
              {list(mine)}
            </section>
          )}
          {rest.length > 0 && (
            <section className="scoreboard-group">
              {mine.length > 0 && <h2>More games</h2>}
              {list(rest)}
            </section>
          )}
        </>
      )}

      <p className="torvik-credit">
        “Ours” is the score predicted by <Link to="/rankings">our own model</Link> before tip-off.
        {predictions ? ` Updated ${new Date(predictions.updatedAt).toLocaleString()}.` : predictionError ? ' Predictions temporarily unavailable.' : ' Loading predictions…'}
        {' '}The model uses no sportsbook odds.
      </p>
      <Disclaimer />

      <Sheet open={picking} onClose={() => setPicking(false)} label="Go to date">
        <DateSheet
          initial={selected ?? todayYMD()}
          marked={new Set(knownCalendar)}
          onCancel={() => setPicking(false)}
          onGo={(d) => {
            setPicking(false)
            setDay(d)
          }}
        />
      </Sheet>
    </div>
  )
}

function DateSheet({ initial, marked, onCancel, onGo }: { initial: string; marked: Set<string>; onCancel: () => void; onGo: (d: string) => void }) {
  const [day, setDay] = useState(initial)
  return (
    <>
      <div className="sheet-bar">
        <button className="glass glass-pill" onClick={onCancel}>
          Cancel
        </button>
        <span className="sheet-title">Go to Date</span>
        <button className="glass glass-pill prominent" onClick={() => onGo(day)}>
          Go
        </button>
      </div>
      <div className="sheet-body">
        <MonthCalendar value={day} onChange={setDay} marked={marked} />
        <button className="today-button" onClick={() => onGo(todayYMD())}>
          Today
        </button>
      </div>
    </>
  )
}
