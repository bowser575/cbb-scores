import type { CSSProperties } from 'react'
import { Link, useParams } from 'react-router-dom'
import { longDate } from '../lib/format'
import { formatStat, REGULAR, STAT_GROUPS, STATS, throughDate, tier, type PlayerFeed, type PlayerStats } from '../lib/players'

const ordinal = (n: number) => {
  const teen = n % 100 >= 11 && n % 100 <= 13
  return `${n}${teen ? 'th' : (['th', 'st', 'nd', 'rd'][n % 10] ?? 'th')}`
}

export function PlayerCard({ stats: p, feed }: { stats: PlayerStats; feed: PlayerFeed }) {
  const { tab = 'scores' } = useParams()
  const regular = p.minPct >= REGULAR
  return (
    <section className="card pcard">
      <div className="pcard-head">
        <h2>Advanced Stats</h2>
        <div className="pcard-tags">
          {p.role && <span className="pcard-role">{p.role}</span>}
          <Link className="pcard-compare" to={`/${tab}/compare?a=${p.id}`} state={{ back: p.name }}>Compare</Link>
        </div>
      </div>
      <div className="pcard-groups">
        {STAT_GROUPS.map((g) => (
          <div key={g.name} className="pcard-group">
            <h3>{g.name}</h3>
            {g.stats.map((key) => {
              const pct = feed.percentile(p, key)
              const s = STATS[key]
              return (
                <div key={key} className="pstat" title={s.about}>
                  <span className="pstat-label">{s.label}</span>
                  <span className="pstat-value num">{formatStat(key, p.values[key])}</span>
                  <span className={`pstat-bar ${pct == null ? '' : tier(pct, key)}`} style={{ '--pct': `${pct ?? 0}%` } as CSSProperties} aria-hidden>
                    <i />
                  </span>
                  <span className="pstat-pct num">
                    {pct ?? '–'}
                    <span className="sr-only">{pct == null ? ' not ranked' : ` ${ordinal(pct)} percentile`}</span>
                  </span>
                </div>
              )
            })}
          </div>
        ))}
      </div>
      <p className="pcard-note">
        {regular
          ? `Bars show the percentile among D-I players with at least ${REGULAR}% of their team's minutes; longer is better, except usage, which only shows how involved a player is. A dash means too few attempts to rank.`
          : `Not ranked: ${p.minPct.toFixed(1)}% of team minutes played, and rankings start at ${REGULAR}%.`}{' '}
        Worked out from ESPN box scores via{' '}
        <a href="https://github.com/sportsdataverse/sportsdataverse-data" target="_blank" rel="noreferrer">SportsDataverse</a>, for games between D-I teams through{' '}
        {longDate(throughDate(feed))}. Box plus/minus is our own estimate, using Bart Torvik's team ratings.
      </p>
    </section>
  )
}
