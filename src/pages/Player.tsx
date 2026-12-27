import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { ChevronUpDown, WifiSlash } from '../components/icons'
import { Link } from '../components/Link'
import { BackButton, Page } from '../components/Page'
import { PlayerCard } from '../components/PlayerCard'
import { CardSkeleton, RowsSkeleton } from '../components/Skeleton'
import { Empty, Headshot, Menu, TeamLogo } from '../components/ui'
import { useTab } from '../components/tabs'
import { careerStats, gameLog, player, type CareerStats, type GameLog } from '../lib/espn'
import { teamTint } from '../lib/colors'
import { monthDay, Season } from '../lib/format'
import { useAddress } from '../lib/address'
import { useResource } from '../lib/hooks'
import { playerFeed } from '../lib/players'

/** The headline averages, by ESPN's column label. */
const HEADLINE = [
  ['PTS', 'Points'],
  ['REB', 'Rebounds'],
  ['AST', 'Assists'],
  ['FG%', 'Field goal %'],
  ['3P%', '3-point %'],
] as const

/** Table columns in the box score's order; anything ESPN leaves out is skipped. */
const CAREER_COLUMNS = ['GP', 'MIN', 'PTS', 'REB', 'AST', 'STL', 'BLK', 'TO', 'FG%', '3P%', 'FT%']
const LOG_COLUMNS = ['MIN', 'PTS', 'FG', '3PT', 'FT', 'REB', 'AST', 'TO', 'STL', 'BLK', 'PF']

const columnsIn = (labels: string[], wanted: string[]) => wanted.map((label) => ({ label, at: labels.indexOf(label) })).filter((c) => c.at >= 0)

export function PlayerPage() {
  const { id = '' } = useParams()
  const navTab = useTab().id
  const [params, setAddress] = useAddress()
  // Without one, ESPN picks the player's latest.
  const season = Season.all.find((y) => String(y) === params.get('season')) ?? null
  const setSeason = (y: number) => setAddress({ season: String(y) })
  const bio = useResource(`player|${id}`, () => player(id))
  const career = useResource(`career|${id}`, () => careerStats(id))
  const log = useResource(`gamelog|${id}|${season ?? '-'}`, () => gameLog(id, season))
  // Keep the season choices up while another season loads.
  const [seasons, setSeasons] = useState<number[]>([])
  if (log.data?.seasons.length && log.data.seasons.join() !== seasons.join()) setSeasons(log.data.seasons)

  const { data: feed, error: noStats } = useResource('players', playerFeed)

  const p = bio.data
  const shown = season ?? log.data?.season ?? null
  const back = p?.name ?? 'Player'
  // The advanced stats cover one season; a player with no games there has no card.
  const advanced = feed && shown === feed.season ? feed.byId.get(id) : undefined

  return (
    <Page
      title={p?.name ?? ''}
      leading={<BackButton />}
      wide
      trailing={
        shown != null &&
        seasons.length > 1 && (
          <Menu items={seasons.map((y) => ({ value: y, label: Season.label(y) }))} value={shown} onChange={setSeason} label="Season" className="glass glass-pill">
            {Season.label(shown)}
            <ChevronUpDown className="updown" />
          </Menu>
        )
      }
    >
      {p ? (
        <>
          <section className="band player-header tinted" style={teamTint(p.teamId ?? '')}>
            <Headshot key={id} src={p.headshot} />
            <div className="player-id">
              <div className="team-name">{p.name}</div>
              {p.teamId && (
                <Link to={`/${navTab}/team/${p.teamId}`} state={{ back }} className="player-team">
                  <TeamLogo id={p.teamId} size={22} />
                  {p.teamName}
                </Link>
              )}
              <div className="team-sub">{[p.jersey && `#${p.jersey}`, p.position, p.year].filter(Boolean).join(' · ')}</div>
              <div className="team-sub">{[p.height, p.weight, p.hometown].filter(Boolean).join(' · ')}</div>
            </div>
          </section>
          {!career.data && !career.error && <CardSkeleton height={76} />}
          {career.data && shown != null && <Headline career={career.data} season={shown} />}
          {!feed && !noStats && (season ?? Season.current) === Season.current && <CardSkeleton height={340} />}
          {feed && advanced && <PlayerCard stats={advanced} feed={feed} />}
          <Log log={log} navTab={navTab} back={back} />
          {career.data && career.data.seasons.length > 0 && <Career career={career.data} />}
          <p className="torvik-credit">Game log and averages from ESPN.</p>
        </>
      ) : bio.error ? (
        <Empty icon={<WifiSlash />} title="Couldn't Load Player" message="Check your connection and try again." action={{ label: 'Retry', onClick: bio.reload }} />
      ) : (
        <>
          <CardSkeleton height={140} />
          <CardSkeleton height={76} />
          <CardSkeleton height={340} />
        </>
      )}
    </Page>
  )
}

function Headline({ career, season }: { career: CareerStats; season: number }) {
  const row = career.seasons.find((s) => s.season === season)
  if (!row) return null
  return (
    <section className="torvik-outlook">
      {HEADLINE.map(([label, name]) => {
        const at = career.labels.indexOf(label)
        return at < 0 ? null : (
          <div key={label} className="outlook-stat">
            <span className="outlook-value num">{row.stats[at] || '–'}</span>
            <span className="outlook-label">{name}</span>
          </div>
        )
      })}
    </section>
  )
}

function Log({ log, navTab, back }: { log: { data: GameLog | undefined; error: boolean; reload: () => void }; navTab: string; back: string }) {
  if (log.error) return <Empty icon={<WifiSlash />} title="Couldn't Load Games" message="Check your connection and try again." action={{ label: 'Retry', onClick: log.reload }} />
  if (!log.data) return <RowsSkeleton rows={12} height={38} plain={false} />
  const { games, labels } = log.data
  if (!games.length) return <p className="quiet">No games played{log.data.season ? ` in ${Season.label(log.data.season)}` : ''}.</p>
  const columns = columnsIn(labels, LOG_COLUMNS)
  return (
    <section className="section">
      <h2 className="section-header">Game Log</h2>
      <div className="card box">
        <div className="box-scroll">
          <table className="box-table player-table">
            <thead>
              <tr className="box-group">
                <th scope="col">Opponent</th>
                <th scope="col">Result</th>
                {columns.map((c) => <th key={c.label} scope="col">{c.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {games.map((g) => (
                <tr key={g.id}>
                  <th scope="row">
                    <Link to={`/${navTab}/game/${g.id}`} state={{ back }} className="box-link log-game">
                      <span className="log-date">{monthDay(g.date)}</span>
                      <TeamLogo id={g.opponentId} size={20} />
                      <span className="log-opp">
                        {g.where === '@' ? '@ ' : ''}
                        <span className="box-name full">{g.opponent}</span>
                        <span className="box-name short">{g.opponentAbbr || g.opponent}</span>
                      </span>
                    </Link>
                  </th>
                  <td className="log-result"><b className={g.result === 'W' ? 'win' : g.result === 'L' ? 'loss' : ''}>{g.result}</b> {g.score}</td>
                  {columns.map((c) => <td key={c.label}>{g.stats[c.at]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

function Career({ career }: { career: CareerStats }) {
  const columns = columnsIn(career.labels, CAREER_COLUMNS)
  return (
    <section className="section">
      <h2 className="section-header">Career Averages</h2>
      <div className="card box">
        <div className="box-scroll">
          <table className="box-table player-table">
            <thead>
              <tr className="box-group">
                <th scope="col">Season</th>
                {columns.map((c) => <th key={c.label} scope="col">{c.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {career.seasons.map((s) => (
                <tr key={`${s.season}|${s.teamId}`}>
                  <th scope="row">
                    <span className="log-game">
                      <TeamLogo id={s.teamId} size={20} />
                      {Season.label(s.season)}
                    </span>
                  </th>
                  {columns.map((c) => <td key={c.label}>{s.stats[c.at]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
