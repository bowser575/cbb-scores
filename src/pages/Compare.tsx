import { Fragment, useEffect, useRef, useState, type CSSProperties } from 'react'
import { useLocation, useParams, useSearchParams } from 'react-router-dom'
import { Camera, ClearCircle, People, Search, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { BackButton, Page } from '../components/Page'
import { CardSkeleton, RowsSkeleton } from '../components/Skeleton'
import { Empty, GlassButton, Headshot, Row, Section, TeamLogo } from '../components/ui'
import { teamTint } from '../lib/colors'
import { teamsById } from '../lib/directory'
import { longDate, monthDay } from '../lib/format'
import { useResource } from '../lib/hooks'
import { better, findPlayers, formatStat, headshotURL, playerFeed, REGULAR, STAT_GROUPS, STATS, throughDate, type PlayerFeed, type PlayerStats, type StatKey } from '../lib/players'

type Slot = 'a' | 'b'
const GROUPS: { name: string; stats: StatKey[] }[] = [{ name: 'Per game', stats: ['ppg', 'rpg', 'apg'] }, ...STAT_GROUPS]
const SUGGESTIONS = 8

/** Two players side by side. The address holds both, so a comparison can be shared. */
export function ComparePage() {
  const { data: feed, error, reload } = useResource('players', playerFeed)
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const [changing, setChanging] = useState<Slot | null>(null)
  const [posing, setPosing] = useState(false)

  const find = (slot: Slot) => feed?.players.find((p) => p.id === params.get(slot))
  const a = find('a')
  const b = find('b')
  const picking: Slot | null = changing ?? (!a ? 'a' : !b ? 'b' : null)
  const choose = (p: PlayerStats) => {
    const next = new URLSearchParams(params)
    next.set(picking!, p.id)
    // Choosing isn't a new screen: back still leaves the comparison.
    setParams(next, { replace: true, state, preventScrollReset: true })
    setChanging(null)
  }

  return (
    <Page
      title="Compare Players"
      leading={<BackButton />}
      trailing={!picking && <GlassButton label="Screenshot view" className="cmp-pose" onClick={() => setPosing(true)}><Camera /></GlassButton>}
      wide
    >
      {feed ? (
        <>
          <section className="card cmp-head">
            <Side p={a} active={picking === 'a'} onChange={() => setChanging('a')} />
            <Side p={b} active={picking === 'b'} onChange={() => setChanging('b')} />
          </section>
          {picking ? (
            <Picker
              key={picking}
              feed={feed}
              other={picking === 'a' ? b : a}
              current={picking === 'a' ? a : b}
              onPick={choose}
              onCancel={changing && a && b ? () => setChanging(null) : undefined}
            />
          ) : (
            a && b && <Comparison a={a} b={b} feed={feed} />
          )}
          {posing && a && b && <ScreenshotView a={a} b={b} feed={feed} onClose={() => setPosing(false)} />}
        </>
      ) : error ? (
        <Empty icon={<WifiSlash />} title="Couldn't Load Players" message="Player stats aren't available right now." action={{ label: 'Retry', onClick: reload }} />
      ) : (
        <>
          <CardSkeleton height={230} />
          <RowsSkeleton rows={8} height={62} plain={false} />
        </>
      )}
    </Page>
  )
}

function Side({ p, active, onChange }: { p?: PlayerStats; active?: boolean; /** Without it, the side is only to look at. */ onChange?: () => void }) {
  const { tab = 'rankings' } = useParams()
  if (!p)
    return (
      <div className="cmp-side">
        <Headshot src={null} />
        <button className={`cmp-change ${active ? 'on' : ''}`} onClick={onChange}>Choose a player</button>
      </div>
    )
  return (
    <div className="cmp-side tinted" style={teamTint(p.team)}>
      <Headshot key={p.id} src={headshotURL(p)} />
      {onChange ? <Link className="cmp-name" to={`/${tab}/player/${p.id}`} state={{ back: 'Compare' }}>{p.name}</Link> : <span className="cmp-name">{p.name}</span>}
      <span className="cmp-team">{teamsById.get(p.team)?.name ?? ''}</span>
      <span className="cmp-sub">{[p.year, p.height, p.role].filter(Boolean).join(' · ')}</span>
      <span className="cmp-sub">{p.gp} games · {p.mpg.toFixed(1)} min</span>
      {onChange && <button className={`cmp-change ${active ? 'on' : ''}`} onClick={onChange} aria-label={`Change ${p.name}`}>Change</button>}
    </div>
  )
}

function Picker({ feed, other, current, onPick, onCancel }: { feed: PlayerFeed; other?: PlayerStats; current?: PlayerStats; onPick: (p: PlayerStats) => void; onCancel?: () => void }) {
  const [query, setQuery] = useState('')
  const term = query.trim()
  // With nothing typed, offer the best players at the other player's position.
  const pool = term ? findPlayers(feed.players, term) : feed.players.filter((p) => p.minPct >= 50 && (!other || p.role === other.role))
  const results = pool
    .filter((p) => p !== other && p !== current)
    .sort((x, y) => (term ? y.minPct - x.minPct : (y.values.bpm ?? -99) - (x.values.bpm ?? -99)))
    .slice(0, term ? 20 : SUGGESTIONS)
  return (
    <>
      <div className="search cmp-search">
        <Search className="search-icon" />
        <input type="search" placeholder="Player or team" value={query} onChange={(e) => setQuery(e.target.value)} autoCorrect="off" spellCheck={false} enterKeyHint="search" aria-label="Search players to compare" />
        {query && (
          <button className="search-clear" onClick={() => setQuery('')} aria-label="Clear search">
            <ClearCircle />
          </button>
        )}
      </div>
      {results.length ? (
        <Section header={term ? 'Players' : other?.role ? `Top ${other.role.toLowerCase()}s` : 'Top players'}>
          {results.map((p) => (
            <button key={p.id} className="cmp-pick" onClick={() => onPick(p)}>
              <Row>
                <TeamLogo id={p.team} size={28} />
                <span className="stack">
                  <span className="title">{p.name}</span>
                  <span className="subtitle">{[teamsById.get(p.team)?.name, p.year, p.role].filter(Boolean).join(' · ')}</span>
                </span>
                <span className="cmp-bpm num">{formatStat('bpm', p.values.bpm)} <small>BPM</small></span>
              </Row>
            </button>
          ))}
        </Section>
      ) : (
        <Empty icon={<People />} title="No Players" message={`Nothing matches “${term}”.`} />
      )}
      {onCancel && <button className="text-button cmp-cancel" onClick={onCancel}>Cancel</button>}
    </>
  )
}

function Comparison({ a, b, feed }: { a: PlayerStats; b: PlayerStats; feed: PlayerFeed }) {
  const unranked = [a, b].filter((p) => p.minPct < REGULAR)
  return (
    <section className="card pcard">
      {GROUPS.map((g) => (
        <div key={g.name} className="cmp-group">
          <h3>{g.name}</h3>
          {g.stats.map((key) => <StatRow key={key} a={a} b={b} stat={key} feed={feed} />)}
        </div>
      ))}
      <p className="pcard-note">
        The better number is highlighted. Bars and the small numbers are percentiles among D-I players with at least {REGULAR}% of their team's minutes. Usage only shows how
        involved a player is, so neither side wins it. An empty bar means too few minutes or attempts to rank.
        {unranked.length > 0 && ` Not ranked: ${unranked.map((p) => `${p.name} (${p.minPct.toFixed(1)}% of minutes)`).join(', ')}.`}{' '}
        Worked out from ESPN box scores via{' '}
        <a href="https://github.com/sportsdataverse/sportsdataverse-data" target="_blank" rel="noreferrer">SportsDataverse</a>, for games between D-I teams through{' '}
        {longDate(throughDate(feed))}. Box plus/minus is our own estimate, using Bart Torvik's team ratings.
      </p>
    </section>
  )
}

/** Both players and every stat sized to fill one phone screen, with none of the site's buttons, so a screenshot catches it all. */
function ScreenshotView({ a, b, feed, onClose }: { a: PlayerStats; b: PlayerStats; feed: PlayerFeed; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
    document.documentElement.classList.add('modal-open')
    return () => document.documentElement.classList.remove('modal-open')
  }, [])
  return (
    <dialog ref={dialog} className="cmp-shot" aria-label={`${a.name} and ${b.name} compared`} onClose={onClose} onClick={() => dialog.current?.close()}>
      <button className="sr-only">Close</button>
      <div className="cmp-head">
        <Side p={a} />
        <Side p={b} />
      </div>
      <div className="cmp-shot-stats">
        {GROUPS.map((g) => (
          <Fragment key={g.name}>
            <h3>{g.name}</h3>
            {g.stats.map((key) => <StatRow key={key} a={a} b={b} stat={key} feed={feed} />)}
          </Fragment>
        ))}
      </div>
      <p className="cmp-shot-foot">
        <b>cbbscores.app</b>
        <span>Bars are D-I percentiles · Through {monthDay(throughDate(feed))}</span>
      </p>
      <span className="cmp-shot-hint" aria-hidden>Tap anywhere to close</span>
    </dialog>
  )
}

function StatRow({ a, b, stat, feed }: { a: PlayerStats; b: PlayerStats; stat: StatKey; feed: PlayerFeed }) {
  const lead = better(feed, a, b, stat)
  return (
    <div className="cmp-row" title={STATS[stat].about}>
      <Half p={a} stat={stat} feed={feed} won={lead === a} />
      <span className="cmp-label">{STATS[stat].label.replace(' per game', '')}</span>
      <Half p={b} stat={stat} feed={feed} won={lead === b} right />
    </div>
  )
}

function Half({ p, stat, feed, won, right }: { p: PlayerStats; stat: StatKey; feed: PlayerFeed; won: boolean; right?: boolean }) {
  const pct = feed.percentile(p, stat)
  return (
    <span style={teamTint(p.team)} className={`cmp-half tinted ${right ? 'right' : ''} ${won ? 'won' : ''}`}>
      <span className="cmp-value num">
        <span className="sr-only">{p.name}: </span>
        <b>{formatStat(stat, p.values[stat])}</b>
        {pct != null && <small><span className="sr-only">percentile </span>{pct}</small>}
        {won && <span className="sr-only"> (better)</span>}
      </span>
      <span className="cmp-bar" style={{ '--pct': `${pct ?? 0}%` } as CSSProperties} aria-hidden><i /></span>
    </span>
  )
}
