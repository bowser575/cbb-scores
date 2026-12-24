import { useMemo, type ReactNode } from 'react'
import { ChevronDown } from '../components/icons'
import { Empty, Menu, type MenuItem, Row, Section, TeamLogo } from '../components/ui'
import { useSavedChoice } from '../lib/address'
import { conferenceItems, teamsById } from '../lib/directory'
import { ordinal } from '../lib/format'
import { favorite, rankConferences, signed, type ModelFeed, type ModelGame, type ModelRecord } from '../lib/model'
import { formatChance } from '../lib/torvik'

/** Noon keeps the date the same in every time zone. */
const dayLabel = (day: string, long = true) =>
  new Date(`${day}T12:00:00`).toLocaleDateString(undefined, long ? { weekday: 'long', month: 'long', day: 'numeric' } : { month: 'short', day: 'numeric' })
const nameOf = (id: string) => teamsById.get(id)?.name ?? id

const VIEWS = [
  { value: 'ratings', label: 'Ratings' },
  { value: 'picks', label: 'Picks' },
] as const

export function Model({ feed }: { feed: ModelFeed }) {
  const [view, setView] = useSavedChoice('view', 'model-view', VIEWS.map((v) => v.value))
  const views = VIEWS.map((v) => (
    <button key={v.value} className="chip" aria-pressed={v.value === view} onClick={() => setView(v.value)}>{v.label}</button>
  ))
  return (
    <>
      {view === 'picks' ? (
        <>
          <div className="chip-row">{views}</div>
          <Picks feed={feed} />
        </>
      ) : (
        <Ratings feed={feed} views={views} />
      )}
      <p className="torvik-credit">
        Our own model, counting games through {dayLabel(feed.through)}. It uses no betting lines, polls or other sites’ ratings.
        {view === 'picks' && (
          <>
            {' '}Torvik’s projections are from <a href="https://barttorvik.com" target="_blank" rel="noreferrer">barttorvik.com</a>, for comparison.
          </>
        )}
        {view === 'ratings' && ' Records count only games between D-I teams.'}{' '}
        Updated {new Date(feed.updatedAt).toLocaleString()}.
      </p>
    </>
  )
}

type Sort = 'net' | 'off' | 'def' | 'tempo'

const SORTS: { value: Sort; label: string }[] = [
  { value: 'net', label: 'Overall' },
  { value: 'off', label: 'Adj. Offense' },
  { value: 'def', label: 'Adj. Defense' },
  { value: 'tempo', label: 'Tempo' },
]

/** The biggest conferences go first, so they aren't lost in a list of 32: ACC, Big 12, Big East, Big Ten, SEC. */
const MAJORS = ['2', '8', '4', '7', '23']
const CONFERENCES: MenuItem<string>[] = [
  { value: 'all', label: 'All conferences' },
  'divider',
  ...conferenceItems.filter((c) => MAJORS.includes(c.value)),
  'divider',
  ...conferenceItems.filter((c) => !MAJORS.includes(c.value)),
]

/** Phones have room for one of these two columns, so the tempo shows when the list is sorted by it. */
export const ratingColumns = (sort: string) => ({
  defense: `trank-num ${sort === 'tempo' ? 'trank-extra' : ''}`,
  tempo: `trank-num ${sort === 'tempo' ? '' : 'trank-extra'}`,
})

const CONFERENCE_IDS = ['all', ...conferenceItems.map((c) => c.value)]

function Ratings({ feed, views }: { feed: ModelFeed; /** Buttons that switch to the picks, at the start of the row of controls. */ views: ReactNode }) {
  const [stored, setConference] = useSavedChoice('conf', 'model-conference', CONFERENCE_IDS)
  const ranked = useMemo(() => rankConferences(feed), [feed])
  const place = ranked.findIndex((c) => c.id === stored)
  const league = place < 0 ? null : { ...ranked[place], label: conferenceItems.find((c) => c.value === stored)?.label ?? 'This conference' }
  const [sort, setSort] = useSavedChoice('sort', 'model-sort', SORTS.map((s) => s.value))
  const columns = ratingColumns(sort)
  const members = league ? feed.teams.filter((t) => t.conf === league.id) : feed.teams
  const teams = [...members].sort((a, b) => (sort === 'net' ? a.rank - b.rank : sort === 'def' ? a.def - b.def : b[sort] - a[sort]))
  return (
    <>
      <div className="chip-row">
        {views}
        <Menu items={SORTS} value={sort} onChange={setSort} label="Sort" className={`chip ${sort === 'net' ? '' : 'on'}`}>
          {sort === 'net' ? 'Sort' : SORTS.find((s) => s.value === sort)?.label} <ChevronDown />
        </Menu>
        {ranked.length > 0 && (
          <Menu items={CONFERENCES} value={league?.id ?? 'all'} onChange={setConference} label="Conference" className={`chip ${league ? 'on' : ''}`}>
            {league?.label ?? 'Conference'} <ChevronDown />
          </Menu>
        )}
      </div>
      {league && (
        <p className="model-tally">
          <b>{ordinal(place + 1)} of {ranked.length} conferences</b>. Its {league.teams} teams average {signed(league.net)}.
        </p>
      )}
      <Section plain>
        <div className="row trank-row trank-head" aria-hidden>
          <span className="rank-number">#</span>
          <span className="trank-team">Team</span>
          <span className="trank-num">Net</span>
          <span className="trank-num">AdjO</span>
          <span className={columns.defense}>AdjD</span>
          <span className={columns.tempo}>Tempo</span>
        </div>
        {teams.map((t) => (
          <Row key={t.id} to={`/rankings/team/${t.id}`} state={{ back: 'HoopsDB' }} className="trank-row">
            <span className="rank-number">{league ? 1 + members.filter((m) => m.rank < t.rank).length : t.rank}</span>
            <TeamLogo id={t.id} size={28} />
            <span className="stack trank-team">
              <span className="title">{nameOf(t.id)}</span>
              <span className="subtitle">
                {t.wins}–{t.losses}
                {league && ` · #${t.rank} D-I`}
              </span>
            </span>
            <span className="trank-num">{signed(t.net)}</span>
            <span className="trank-num">{t.off.toFixed(1)}</span>
            <span className={columns.defense}>{t.def.toFixed(1)}</span>
            <span className={columns.tempo}>{t.tempo.toFixed(1)}</span>
          </Row>
        ))}
      </Section>
    </>
  )
}

function Picks({ feed }: { feed: ModelFeed }) {
  const days = [...new Set(feed.games.map((g) => g.day))].sort()
  const tip = (g: ModelGame) => (g.tip ? Date.parse(g.tip) : Infinity)
  return (
    <>
      <Tally record={feed.record} />
      {days.length === 0 && <Empty title="No Games" message="Nothing is scheduled in the next few days." />}
      {days.map((day) => (
        <Section key={day} header={dayLabel(day)} plain>
          {feed.games
            .filter((g) => g.day === day)
            .sort((a, b) => tip(a) - tip(b))
            .map((g) => (
              <Pick key={g.id} game={g} />
            ))}
        </Section>
      ))}
    </>
  )
}

/** How the picks saved before tip-off have done against Torvik's. */
function Tally({ record: { games, since, ours, torvik } }: { record: ModelRecord }) {
  return (
    <p className="model-tally">
      {games && since && ours != null && torvik != null ? (
        <>
          Average miss since {dayLabel(since, false)}, {games} game{games === 1 ? '' : 's'}: <b>ours {ours.toFixed(2)}</b>, Torvik {torvik.toFixed(2)}. Lower is better.
        </>
      ) : (
        'Picks are saved before tip-off and scored against Torvik’s once games finish.'
      )}
    </p>
  )
}

function Pick({ game }: { game: ModelGame }) {
  const ours = favorite(game, game.ours)
  const theirs = game.torvik && favorite(game, game.torvik)
  const time = game.tip ? new Date(game.tip).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : 'Time TBD'
  return (
    <Row to={`/rankings/game/${game.id}`} state={{ back: 'HoopsDB' }} className="model-pick">
      <span className="stack">
        <span className="title">
          {nameOf(game.away)} {game.neutral ? 'vs.' : 'at'} {nameOf(game.home)}
        </span>
        <span className="subtitle">
          {time}
          {theirs && ` · Torvik: ${nameOf(theirs.id)} by ${theirs.by.toFixed(1)}`}
        </span>
      </span>
      <TeamLogo id={ours.id} size={24} />
      <span className="trank-num" aria-label={`${nameOf(ours.id)} by ${ours.by.toFixed(1)}, ${formatChance(ours.chance)} to win`}>
        by {ours.by.toFixed(1)}
        <small>{formatChance(ours.chance)}</small>
      </span>
    </Row>
  )
}
