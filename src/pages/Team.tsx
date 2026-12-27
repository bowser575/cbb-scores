import { useParams } from 'react-router-dom'
import { Calendar, ChevronUpDown, People, Star, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { RowsSkeleton, SlateSkeleton } from '../components/Skeleton'
import { BackButton, Page } from '../components/Page'
import { TeamStatSheet } from '../components/TeamStatSheet'
import { Empty, GlassButton, Menu, Row, Section, Segmented, TeamLogo } from '../components/ui'
import { useTab } from '../components/tabs'
import { useAddress, useChoice } from '../lib/address'
import { teamTint } from '../lib/colors'
import { splitName, teamsById } from '../lib/directory'
import { awaitingTip, hasPlayerPage, refreshDelay, roster, schedule, statusText, type Game, type Roster, type TeamSchedule } from '../lib/espn'
import { monthDay, Season } from '../lib/format'
import { useFavorites, useResource } from '../lib/hooks'
import { modelFeed, projectionFor, projectRecord, signed, teamRating, type ModelFeed } from '../lib/model'
import { formatChance } from '../lib/torvik'

const TABS = ['schedule', 'stats', 'roster'] as const

export function TeamPage() {
  const { id = '' } = useParams()
  const navTab = useTab().id
  const info = teamsById.get(id)
  const favorites = useFavorites()
  const [tab, setTab] = useChoice('view', TABS)
  const [params, setAddress] = useAddress()
  const season = Season.all.find((y) => String(y) === params.get('season')) ?? Season.current
  const setSeason = (y: number) => setAddress({ season: y === Season.current ? null : String(y) })
  const starred = favorites.has(id)

  const sched = useResource(`schedule|${id}|${season}`, () => schedule(id, season), (s) => refreshDelay(s.games))
  const ros = useResource(tab === 'roster' ? `roster|${id}|${season}` : null, () => roster(id, season))
  const { data: feed, error: noRatings } = useResource('model', modelFeed)
  const model = feed?.season === season ? feed : undefined

  const title = info?.name ?? 'Team'
  const names = info ? splitName(info) : null
  const subtitle = [names?.mascot, teamSubtitle(sched.data, id)].filter(Boolean).join(' · ')

  return (
    <Page wide
      title={title}
      ownHeading
      leading={<BackButton />}
      trailing={
        <>
          <Menu
            items={Season.all.map((y) => ({ value: y, label: Season.label(y) }))}
            value={season}
            onChange={setSeason}
            label="Season"
            className="glass glass-pill"
          >
            {Season.label(season)}
            <ChevronUpDown className="updown" />
          </Menu>
          <GlassButton
            label={starred ? 'Remove from My Teams' : 'Add to My Teams'}
            onClick={() => favorites.toggle(id)}
            pressed={starred}
            className="star-button"
          >
            <Star filled={starred} />
          </GlassButton>
        </>
      }
    >
      <section className="band team-header tinted" style={teamTint(id)}>
        <TeamLogo id={id} size={72} />
        <div>
          <div className="team-name">{names?.school ?? title}</div>
          <div className="team-sub">{subtitle}</div>
        </div>
      </section>

      {season === Season.current && !noRatings && !sched.error && (!feed || !sched.data)
        ? <div className="team-outlook pending" />
        : <Outlook schedule={sched.data} teamId={id} feed={model} />}

      <div className="controls">
        <Segmented
          label="View"
          options={[
            { value: 'schedule', label: 'Schedule' },
            { value: 'stats', label: 'Stats' },
            { value: 'roster', label: 'Roster' },
          ]}
          value={tab}
          onChange={setTab}
        />
      </div>

      {tab === 'schedule' ? (
        <ScheduleList result={sched} teamId={id} season={season} navTab={navTab} back={title} feed={model} />
      ) : tab === 'stats' ? (
        <TeamStatSheet teamId={id} season={season} model={model} />
      ) : (
        <RosterList key={`${id}|${season}`} result={ros} season={season} navTab={navTab} back={title} />
      )}

      <Outlook schedule={sched.data} teamId={id} feed={model} note />
    </Page>
  )
}

function teamSubtitle(s: TeamSchedule | undefined, teamId: string): string | null {
  if (!s) return null
  // ESPN sends today's record and standing whichever season you ask for.
  const current = s.season === Season.current
  let record = current ? s.record : null
  if (!record) {
    const finals = s.games.filter((g) => g.state === 'final')
    const wins = finals.filter((g) => (g.home.id === teamId ? g.home : g.away).winner).length
    if (finals.length) record = `${wins}-${finals.length - wins}`
  }
  const parts = [record, current && s.standing].filter(Boolean)
  return parts.length ? parts.join(' · ') : null
}

/** Our ratings for the team and a projected final record, or with `note` the small print about them. */
function Outlook({ schedule: s, teamId, feed, note }: { schedule?: TeamSchedule; teamId: string; feed?: ModelFeed; note?: boolean }) {
  if (!feed || !s) return null
  const rating = teamRating(feed, teamId)
  if (!rating) return null
  const { wins, losses, left, unknown, projWins, projLosses } = projectRecord(s.games, teamId, feed)
  const stats: [label: string, value: string, detail: string][] = [
    ...(left > 0 ? [['Projected', `${projWins}–${projLosses}`, `${left} left`] as [string, string, string]] : []),
    ['Net rating', signed(rating.net), `#${rating.rank}`],
    ['Offense', rating.off.toFixed(1), `#${rating.offRank}`],
    ['Defense', rating.def.toFixed(1), `#${rating.defRank}`],
    ['Tempo', rating.tempo.toFixed(1), `#${rating.tempoRank}`],
  ]
  if (note) return (
    <p className="outlook-note">
      {left > 0 && `Projected record is ${wins}–${losses} so far, plus our win chance in ${left} game${left === 1 ? '' : 's'} left`}
      {left > 0 && unknown > 0 && ` (${unknown} without a prediction not counted)`}
      {left > 0 && '. '}
      Ratings are points per 100 possessions from <Link to="/rankings">our own model</Link>, ranked among all D-I teams.
    </p>
  )

  return (
    <dl className="team-outlook">
      {stats.map(([label, value, detail]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd className="num">{value}</dd>
          <dd>{detail}</dd>
        </div>
      ))}
    </dl>
  )
}

type Res<T> = { data: T | undefined; error: boolean; reload: () => void }

/** The season in date order, with headings that pick out live games and the next one. */
function ScheduleList({ result, teamId, season, navTab, back, feed }: { result: Res<TeamSchedule>; teamId: string; season: number; navTab: string; back: string; feed?: ModelFeed }) {
  if (result.error) return <LoadError reload={result.reload} />
  if (!result.data) return <SlateSkeleton games={30} schedule />
  const { games } = result.data
  if (!games.length) return <Empty icon={<Calendar />} title="No Games" message={`No schedule for ${Season.label(season)}.`} />

  const next = games.find((g) => awaitingTip(g))
  const now = games.findIndex((g) => g === next || g.state === 'live')
  const heading = (g: Game, i: number) =>
    g.state === 'live' ? 'Live' : g === next ? 'Next game' : g.state === 'final' || now < 0 || i < now ? 'Results' : 'Upcoming'
  const groups: { label: string; games: Game[] }[] = []
  games.forEach((g, i) => {
    const label = heading(g, i)
    const last = groups[groups.length - 1]
    if (last?.label === label) last.games.push(g)
    else groups.push({ label, games: [g] })
  })
  const columns = (label: string, games: Game[]) => {
    if (label === 'Next game' || label === 'Upcoming') return ['Ours', 'Win']
    // ESPN's schedule usually leaves out the score of a game under way.
    return [games.some((g) => g.home.score) ? 'Score' : '', '']
  }
  return (
    <div className="slate sched">
      {groups.map(({ label, games }) => (
        <section key={games[0].id}>
          <div className="slate-head">
            <div>
              <h3 className={label.toLowerCase()}>{label}</h3>
              {columns(label, games).map((c, i) => <span key={i}>{c}</span>)}
            </div>
            {/* Wide screens run a long list down two columns; the second needs its own headings. */}
            {games.length > 3 && <div className="slate-head-2" aria-hidden><span />{columns(label, games).map((c, i) => <span key={i}>{c}</span>)}</div>}
          </div>
          <div className={games.length > 3 ? 'sched-games' : undefined}>
            {games.map((g) => (
              <ScheduleRow key={g.id} game={g} teamId={teamId} to={`/${navTab}/game/${g.id}`} back={back} feed={feed} detailed={g === next || g.state === 'live'} />
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}

function ScheduleRow({ game, teamId, to, back, feed, detailed }: { game: Game; teamId: string; to: string; back: string; feed?: ModelFeed; /** Adds a line with the time, channel and event. */ detailed: boolean }) {
  const { state } = game
  const me = game.home.id === teamId ? game.home : game.away
  const opp = game.home.id === teamId ? game.away : game.home
  const away = !me.isHome && !game.neutral
  const played = state === 'live' || state === 'final'
  const proj = awaitingTip(game) ? projectionFor(game, teamId, feed) : null
  const tv = state === 'pre' || state === 'live' ? game.tv.split(', ')[0] : ''
  const overtime = state === 'final' ? statusText(game).replace(/^Final\/?/, '') : ''

  // The numbers mean little without their headings, so spell them out.
  const label = [
    `${monthDay(game.date)}, ${away ? 'at' : 'versus'} ${opp.rank ? `number ${opp.rank} ` : ''}${opp.name}`,
    state === 'final' && `${me.winner ? 'Won' : 'Lost'} ${me.score} to ${opp.score}`,
    state === 'live' && me.score && `${me.score} to ${opp.score}`,
    statusText(game),
    proj && `Our prediction: ${proj.score} to ${proj.oppScore}, ${formatChance(proj.chance)} to win`,
    tv && `On ${tv}`,
    detailed && game.note,
  ].filter(Boolean).join('. ')

  return (
    <Link to={to} state={{ back }} className="slate-game" aria-label={label}>
      <div className="slate-team">
        <span className="slate-name">
          <span className="sched-date">{monthDay(game.date)}</span>
          <span className="sched-where">{away ? '@' : 'vs'}</span>
          <TeamLogo id={opp.id} size={22} />
          <b>{opp.name}</b>
          {opp.rank && <small>{opp.rank}</small>}
          {!detailed && (
            <span className="slate-aside">
              {/* Hidden whole when there's no room, so the space matters. */}
              {' '}
              <span>
                {state === 'final' ? overtime : statusText(game).replace(/:00(?=\s?[AP]M)/i, '')}
                {tv && <span className="sched-tv"> · {tv}</span>}
              </span>
            </span>
          )}
        </span>
        <span className="sched-score">{played ? me.score && `${me.score}–${opp.score}` : proj && `${proj.score}–${proj.oppScore}`}</span>
        {state === 'final'
          ? <span className={me.winner ? 'sched-win' : 'sched-loss'}>{me.winner ? 'W' : 'L'}</span>
          : <span className={proj && proj.chance >= 0.5 ? 'sched-fav' : 'sched-chance'}>{proj && formatChance(proj.chance)}</span>}
      </div>
      {detailed && (
        <div className="slate-note">
          <span className={state}>{statusText(game)}</span>
          {[tv, game.note].filter(Boolean).map((t) => ` · ${t}`)}
        </div>
      )}
    </Link>
  )
}

const POSITION_ORDER = ['Guard', 'Forward', 'Center']

function RosterList({ result, season, navTab, back }: { result: Res<Roster>; season: number; navTab: string; back: string }) {
  if (result.error) return <LoadError reload={result.reload} />
  if (!result.data) return <RowsSkeleton rows={14} height={48} plain={false} />
  const { coach, players } = result.data
  if (!players.length) return <Empty icon={<People />} title="No Roster" message={`No roster for ${Season.label(season)}.`} />

  const positions = [...new Set(players.map((p) => p.position))].sort((a, b) => {
    const ia = POSITION_ORDER.indexOf(a)
    const ib = POSITION_ORDER.indexOf(b)
    return (ia < 0 ? 9 : ia) - (ib < 0 ? 9 : ib) || a.localeCompare(b)
  })

  return (
    <>
      {coach && (
        <Section>
          <div className="row labeled">
            <span>Head Coach</span>
            <span className="secondary">{coach}</span>
          </div>
        </Section>
      )}
      {positions.map((pos) => (
        <Section key={pos} header={`${pos}s`}>
          {players
            .filter((p) => p.position === pos)
            .map((p) => (
              <Row key={p.id} to={hasPlayerPage(p.id) ? `/${navTab}/player/${p.id}` : undefined} state={{ back }} className="roster-row" inset={62}>
                <span className="jersey num">{p.jersey && `#${p.jersey}`}</span>
                <span className="title">{p.name}</span>
                <span className="secondary">{[p.height, p.year].filter(Boolean).join(' · ')}</span>
              </Row>
            ))}
        </Section>
      ))}
    </>
  )
}

function LoadError({ reload }: { reload: () => void }) {
  return <Empty icon={<WifiSlash />} title="Couldn't Load" message="Check your connection and try again." action={{ label: 'Retry', onClick: reload }} />
}
