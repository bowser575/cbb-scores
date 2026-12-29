import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { ClearCircle, People, Search, Share, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { BackButton, Page } from '../components/Page'
import { CardSkeleton, RowsSkeleton } from '../components/Skeleton'
import { Empty, GlassButton, Headshot, Row, Section, TeamLogo } from '../components/ui'
import { useTab } from '../components/tabs'
import { track } from '../lib/analytics'
import { teamTint } from '../lib/colors'
import { comparisonImage } from '../lib/comparisonImage'
import { teamsById } from '../lib/directory'
import { longDate } from '../lib/format'
import { useDarkMode, usePhone, useResource } from '../lib/hooks'
import { better, COMPARED, comparedLabel, findPlayers, formatStat, headshotURL, playerFeed, REGULAR, STATS, throughDate, type PlayerFeed, type PlayerStats, type StatKey } from '../lib/players'

type Slot = 'a' | 'b'
const SUGGESTIONS = 8

/** Two players side by side. The address holds both, so a comparison can be shared. */
export function ComparePage() {
  const { data: feed, error, reload } = useResource('players', playerFeed)
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const [changing, setChanging] = useState<Slot | null>(null)
  const phone = usePhone()

  const find = (slot: Slot) => feed?.players.find((p) => p.id === params.get(slot))
  const a = find('a')
  const b = find('b')
  const pair = a && b ? [a.name, b.name].sort().join(' vs ') : null
  useEffect(() => {
    if (pair) void track({ url: '/compare', title: 'Compare Players', name: 'Player comparison', data: { pair } })
  }, [pair])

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
      trailing={phone && feed && a && b && !picking && <ShareButton a={a} b={b} feed={feed} />}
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

function Side({ p, active, onChange }: { p?: PlayerStats; active: boolean; onChange: () => void }) {
  const tab = useTab().id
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
      <Link className="cmp-name" to={`/${tab}/player/${p.id}`} state={{ back: 'Compare' }}>{p.name}</Link>
      <span className="cmp-team">{teamsById.get(p.team)?.name ?? ''}</span>
      <span className="cmp-sub">{[p.year, p.height, p.role].filter(Boolean).join(' · ')}</span>
      <span className="cmp-sub">{p.gp} games · {p.mpg.toFixed(1)} min</span>
      <button className={`cmp-change ${active ? 'on' : ''}`} onClick={onChange} aria-label={`Change ${p.name}`}>Change</button>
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
      {COMPARED.map((g) => (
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

/** Opens the phone's share menu with a picture of the comparison. */
function ShareButton({ a, b, feed }: { a: PlayerStats; b: PlayerStats; feed: PlayerFeed }) {
  const dark = useDarkMode()
  const [picture, setPicture] = useState<File | null>(null)
  const [saving, setSaving] = useState(false)
  // Made ahead of time, because iPhones only open the share menu straight from a tap.
  useEffect(() => {
    let current = true
    setPicture(null)
    comparisonImage(a, b, feed, dark).then(
      (file) => current && setPicture(file),
      () => {
        // The button stays dimmed; the comparison itself is still on the page.
      },
    )
    return () => {
      current = false
    }
  }, [a, b, feed, dark])

  const share = async (file: File) => {
    // Just the picture: adding a link or text makes iPhones send those as separate messages.
    const data = { files: [file] }
    if (!navigator.canShare?.(data)) return setSaving(true)
    try {
      await navigator.share(data)
    } catch (e) {
      // Closing the menu, or tapping again while it opens, isn't a failure.
      if (!['AbortError', 'InvalidStateError'].includes((e as Error).name)) setSaving(true)
    }
  }
  return (
    <>
      <GlassButton label="Share a picture" disabled={!picture} onClick={() => picture && share(picture)}><Share /></GlassButton>
      {saving && picture && <SavePicture file={picture} onClose={() => setSaving(false)} />}
    </>
  )
}

/** The picture itself, for browsers that can't open a share menu. */
function SavePicture({ file, onClose }: { file: File; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [src, setSrc] = useState('')
  useEffect(() => {
    const url = URL.createObjectURL(file)
    setSrc(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  useEffect(() => {
    dialog.current?.showModal()
    document.documentElement.classList.add('modal-open')
    return () => document.documentElement.classList.remove('modal-open')
  }, [])
  return (
    <dialog ref={dialog} className="cmp-save" aria-label="Save the picture" onClose={onClose}>
      <p>Touch and hold to save</p>
      {src && <img src={src} alt={file.name.replace('.png', '')} />}
      <button className="text-button" onClick={() => dialog.current?.close()}>Done</button>
    </dialog>
  )
}

function StatRow({ a, b, stat, feed }: { a: PlayerStats; b: PlayerStats; stat: StatKey; feed: PlayerFeed }) {
  const lead = better(feed, a, b, stat)
  return (
    <div className="cmp-row" title={STATS[stat].about}>
      <Half p={a} stat={stat} feed={feed} won={lead === a} />
      <span className="cmp-label">{comparedLabel(stat)}</span>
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
