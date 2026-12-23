import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Calendar, ChevronRight, ChevronUpDown, People, Star, WifiSlash } from '../components/icons'
import { BackButton, Page } from '../components/Page'
import { TeamStatSheet } from '../components/TeamStatSheet'
import { Empty, GlassButton, Menu, Rank, Row, Section, Segmented, Spinner, TeamLogo } from '../components/ui'
import { splitName, teamsById } from '../lib/directory'
import { hasPlayerPage, refreshDelay, roster, schedule, statusText, type Game, type Roster, type TeamSchedule } from '../lib/espn'
import { monthDay, Season } from '../lib/format'
import { useFavorites, useResource } from '../lib/hooks'
import { modelFeed, projectionFor, projectRecord, signed, teamRating, type ModelFeed } from '../lib/model'
import { formatChance } from '../lib/torvik'

type Tab = 'schedule' | 'stats' | 'roster'

export function TeamPage() {
  const { id = '', tab: navTab = 'teams' } = useParams()
  const info = teamsById.get(id)
  const favorites = useFavorites()
  const [tab, setTab] = useState<Tab>('schedule')
  const [season, setSeason] = useState(Season.current)
  const starred = favorites.has(id)

  const sched = useResource(`schedule|${id}|${season}`, () => schedule(id, season), (s) => refreshDelay(s.games))
  const ros = useResource(tab === 'roster' ? `roster|${id}|${season}` : null, () => roster(id, season))
  const { data: feed } = useResource('model', modelFeed)
  const model = feed?.season === season ? feed : undefined

  const title = info?.name ?? 'Team'
  const names = info ? splitName(info) : null
  const subtitle = [names?.mascot, teamSubtitle(sched.data, id)].filter(Boolean).join(' · ')

  return (
    <Page
      title={title}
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
      <section className="card team-header">
        <TeamLogo id={id} size={72} />
        <div className="team-name">{names?.school ?? title}</div>
        <div className="team-sub">{subtitle}</div>
      </section>

      <Outlook schedule={sched.data} teamId={id} feed={model} />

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
    </Page>
  )
}

function teamSubtitle(s: TeamSchedule | undefined, teamId: string): string | null {
  if (!s) return null
  let record = s.record
  if (!record) {
    const finals = s.games.filter((g) => g.state === 'final')
    const wins = finals.filter((g) => (g.home.id === teamId ? g.home : g.away).winner).length
    if (finals.length) record = `${wins}-${finals.length - wins}`
  }
  const parts = [record, s.standing].filter(Boolean)
  return parts.length ? parts.join(' · ') : null
}

/** Our ratings for the team and a projected final record. */
function Outlook({ schedule: s, teamId, feed }: { schedule?: TeamSchedule; teamId: string; feed?: ModelFeed }) {
  if (!feed || !s) return null
  const rating = teamRating(feed, teamId)
  if (!rating) return null
  const { wins, losses, left, unknown, projWins, projLosses } = projectRecord(s.games, teamId, feed)
  const stats: [label: string, value: string, rank?: number][] = [
    ['HoopsDB rank', `#${rating.rank}`],
    ...(left > 0 ? [['Projected', `${projWins}–${projLosses}`] as [string, string]] : []),
    ['Net rating', signed(rating.net)],
    ['Offense', rating.off.toFixed(1), rating.offRank],
    ['Defense', rating.def.toFixed(1), rating.defRank],
    ['Tempo', rating.tempo.toFixed(1), rating.tempoRank],
  ]

  return (
    <section className="card torvik-outlook team-outlook">
      {stats.map(([label, value, rank]) => (
        <div key={label} className="outlook-stat">
          <span className="outlook-value num">{value}</span>
          <span className="outlook-label">
            {label}
            {rank && ` · #${rank}`}
          </span>
        </div>
      ))}
      <p className="outlook-note">
        {left > 0 && `Projected record is ${wins}–${losses} so far, plus our win chance in ${left} game${left === 1 ? '' : 's'} left`}
        {left > 0 && unknown > 0 && ` (${unknown} without a prediction not counted)`}
        {left > 0 && '. '}
        Ratings are points per 100 possessions from <Link to="/rankings">our own model</Link>.
      </p>
    </section>
  )
}

type Res<T> = { data: T | undefined; error: boolean; reload: () => void }

function ScheduleList({ result, teamId, season, navTab, back, feed }: { result: Res<TeamSchedule>; teamId: string; season: number; navTab: string; back: string; feed?: ModelFeed }) {
  if (result.error) return <LoadError reload={result.reload} />
  if (!result.data) return <Spinner block />
  if (!result.data.games.length) return <Empty icon={<Calendar />} title="No Games" message={`No schedule for ${Season.label(season)}.`} />
  return (
    <Section>
      {result.data.games.map((g) => (
        <ScheduleRow key={g.id} game={g} teamId={teamId} to={`/${navTab}/game/${g.id}`} back={back} feed={feed} />
      ))}
    </Section>
  )
}

function ScheduleRow({ game, teamId, to, back, feed }: { game: Game; teamId: string; to: string; back: string; feed?: ModelFeed }) {
  const me = game.home.id === teamId ? game.home : game.away
  const opp = game.home.id === teamId ? game.away : game.home
  const where = me.isHome || game.neutral ? 'vs' : '@'
  const proj = game.state === 'pre' ? projectionFor(game, teamId, feed) : null

  return (
    <Link to={to} state={{ back }} className="row row-link sched-row">
      <span className="sched-date">{monthDay(game.date)}</span>
      <TeamLogo id={opp.id} size={24} />
      <span className="sched-where">{where}</span>
      <Rank rank={opp.rank} />
      <span className="sched-opp">{opp.name}</span>
      {game.state === 'final' ? (
        <span className="sched-result">
          <b className={me.winner ? 'win' : 'loss'}>{me.winner ? 'W' : 'L'}</b>
          <span className="num">
            {me.score}–{opp.score}
          </span>
        </span>
      ) : game.state === 'live' ? (
        <span className="sched-result live num">
          {me.score}–{opp.score}
        </span>
      ) : (
        <span className="sched-upcoming">
          <span>{statusText(game)}</span>
          {game.tv && <span className="sched-tv">{game.tv}</span>}
          {proj && (
            <span className={`sched-proj ${proj.chance >= 0.5 ? 'fav' : ''}`} title="Our projected score and win chance">
              {proj.score}–{proj.oppScore} · {formatChance(proj.chance)}
            </span>
          )}
        </span>
      )}
      <ChevronRight className="chevron" />
    </Link>
  )
}

const POSITION_ORDER = ['Guard', 'Forward', 'Center']

function RosterList({ result, season, navTab, back }: { result: Res<Roster>; season: number; navTab: string; back: string }) {
  if (result.error) return <LoadError reload={result.reload} />
  if (!result.data) return <Spinner block />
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
