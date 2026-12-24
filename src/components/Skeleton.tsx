import type { CSSProperties } from 'react'

/* Placeholders the size of what's loading, so pages don't jump when it arrives. */

const WIDTHS = [38, 52, 44, 60, 34, 48]
/** Enough to fill a tall screen; any more only needs its height. */
const DRAWN = 24

const Bone = ({ width, className = '' }: { width?: number; className?: string }) => (
  <i className={`bone ${className}`} style={width ? { width: `${width}%` } : undefined} />
)

const Loading = () => <span className="sr-only" role="status">Loading…</span>

const drawn = (count: number) => Array.from({ length: Math.min(count, DRAWN) }, (_, i) => i)

/** Games, as on the scoreboard (two lines each) or a team's schedule (one). */
export function SlateSkeleton({ games, schedule }: { games: number; schedule?: boolean }) {
  const line = (i: number) => (
    <div className="slate-team">
      <span className="slate-name"><Bone className="round" /><Bone width={WIDTHS[i % WIDTHS.length]} /></span>
      <Bone className="number" />
    </div>
  )
  return (
    <div className={`slate skeleton ${schedule ? 'sched' : 'two-up no-ours no-lines'}`} style={{ '--games': games } as CSSProperties}>
      <Loading />
      <div className="slate-head"><div>&nbsp;</div></div>
      <div className={schedule ? undefined : 'slate-games'}>
        {drawn(games).map((i) => (
          <div key={i} className="slate-game">
            {line(i)}
            {!schedule && line(i + 3)}
          </div>
        ))}
      </div>
    </div>
  )
}

/** Rows of a ranking, roster or standings table. */
export function RowsSkeleton({ rows, height, plain = true, chips }: { rows: number; height: number; plain?: boolean; /** Leaves room for a row of controls that comes with the rows. */ chips?: boolean }) {
  const list = (
    <div className={`list skeleton ${plain ? 'plain' : ''}`}>
      <Loading />
      {drawn(rows).map((i) => (
        <div key={i} className="row" style={{ height }}>
          <Bone className="round" />
          <Bone width={WIDTHS[i % WIDTHS.length]} />
          <Bone className="number" />
        </div>
      ))}
    </div>
  )
  return chips ? <><div className="chip-row pending" aria-hidden><span className="chip" /></div>{list}</> : list
}

export const CardSkeleton = ({ height }: { height: number }) => (
  <div className="card skeleton" style={{ height }}><Loading /></div>
)
