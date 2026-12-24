import type { ReactNode } from 'react'
import { longDate, Season } from '../lib/format'
import { useResource } from '../lib/hooks'
import { averages, FEED, signed, type ModelFeed } from '../lib/model'
import { parseTeamStats, rankIn, rankTier, TEAM_STAT_GROUPS, teamStat, type Ranked } from '../lib/teamStats'
import { ListNumber, WifiSlash } from './icons'
import { RowsSkeleton } from './Skeleton'
import { Empty } from './ui'

async function teamStatsFeed() {
  const response = await fetch(FEED.replace(/ratings([^/]*)$/, 'stats$1'), { cache: 'no-cache' })
  if (!response.ok) throw new Error('Team stats unavailable')
  return parseTeamStats(await response.json())
}

function Cell({ stat, rated, span, format = (v) => v.toFixed(1) }: { stat: Ranked | null; rated?: boolean; span?: number; format?: (v: number) => string }) {
  if (!stat) return <td colSpan={span}>–</td>
  return (
    <td colSpan={span} className={rated ? `rated ${rankTier(stat)}` : undefined}>
      <b>{format(stat.value)}</b>
      <small>
        <span className="sr-only">ranked </span>
        {stat.rank}
      </small>
    </td>
  )
}

/** Each group repeats the column headings, so they're always near the numbers. */
const Group = ({ name, unit }: { name: string; unit?: string }) => (
  <tr className="tstats-group">
    <th scope="rowgroup">
      {name}
      {unit && <small> · {unit}</small>}
    </th>
    <td aria-hidden>Offense</td>
    <td aria-hidden>Defense</td>
    <td aria-hidden>D-I avg</td>
  </tr>
)

const Line = ({ label, average, children }: { label: string; average: string; children: ReactNode }) => (
  <tr>
    <th scope="row">{label}</th>
    {children}
    <td className="tstats-avg">{average}</td>
  </tr>
)

/** What a team does and allows, ranked against the rest of D-I. */
export function TeamStatSheet({ teamId, season, model }: { teamId: string; season: number; model?: ModelFeed }) {
  const { data, error, reload } = useResource('team-stats', teamStatsFeed)
  if (error) return <Empty icon={<WifiSlash />} title="Stats Unavailable" message="Team stats can't be loaded right now. Try again in a few minutes." action={{ label: 'Retry', onClick: reload }} />
  if (!data) return <RowsSkeleton rows={24} height={28} plain={false} />
  const line = data.teams.get(teamId)
  if (data.season !== season || !line) {
    return <Empty icon={<ListNumber />} title="No Stats" message={data.season === season ? 'No games against D-I teams yet.' : `Team stats are only available for ${Season.label(data.season)}.`} />
  }

  const team = model?.teams.find((t) => t.id === teamId)
  const national = model && averages(model)
  const all = model?.teams ?? []
  return (
    <section className="slate">
      <table className="tstats">
        <thead>
          <tr className="tstats-group">
            <th>Overall</th>
            <th scope="col">Offense</th>
            <th scope="col">Defense</th>
            <th scope="col">D-I avg</th>
          </tr>
        </thead>
        <tbody>
          {team && national && (
            <>
              <Line label="Adj. efficiency" average={national.efficiency.toFixed(1)}>
                <Cell rated stat={rankIn(all.map((t) => t.off), team.off, 'high')} />
                <Cell rated stat={rankIn(all.map((t) => t.def), team.def, 'low')} />
              </Line>
              <Line label="Tempo" average={national.tempo.toFixed(1)}>
                <Cell span={2} stat={rankIn(all.map((t) => t.tempo), team.tempo, 'high')} />
              </Line>
            </>
          )}
          <Line label="Schedule" average="0.0">
            <Cell span={2} format={signed} stat={rankIn([...data.teams.values()].map((t) => t.schedule), line.schedule, 'high')} />
          </Line>
        </tbody>
        {TEAM_STAT_GROUPS.map(({ name, unit, stats }) => (
          <tbody key={name}>
            <Group name={name} unit={unit} />
            {stats.map((s) => (
              <Line key={s.key} label={s.label} average={data.average[data.keys.indexOf(s.key)]?.toFixed(1) ?? '–'}>
                <Cell rated={!!s.good} stat={teamStat(data, teamId, s, 'offense')} />
                <Cell rated={!!s.good} stat={teamStat(data, teamId, s, 'defense')} />
              </Line>
            ))}
          </tbody>
        ))}
      </table>
      <p className="tstats-note">
        The small number is the D-I rank: first is best in colored stats (orange is good, blue is poor) and highest in the rest. {line.games} game{line.games === 1 ? '' : 's'} against D-I
        teams through {longDate(new Date(`${data.through}T12:00:00`))}.
      </p>
      <details className="tstats-note">
        <summary>What the stats mean</summary>
        Defense is what opponents do against them. Effective FG% (eFG%) counts a made three as one and a half baskets. FT rate is free throws tried per 100 shots, and schedule is the average opponent’s net rating. Fast breaks are
        shots within 6 seconds of a rebound or steal, and half court is every other shot.
      </details>
    </section>
  )
}
