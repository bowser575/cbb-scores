import { useState, type KeyboardEvent } from 'react'
import { useChoice } from '../lib/address'
import { teamTint } from '../lib/colors'
import type { GameSummary, Play, Shot } from '../lib/espn'
import { ChevronUpDown } from './icons'
import { Menu, Segmented } from './ui'

/* Every field goal attempt on a half court. One unit is one foot, with the rim at (25, 0). */

const BASELINE = -5.25
const DEPTH = 36
/** Men's college three-point line: 22' 1¾" from the rim, straightening 21' 7⅞" out in the corners. */
const ARC = 22.146
const CORNER = 21.656
const ARC_START = Math.sqrt(ARC ** 2 - CORNER ** 2)

type Attempt = Play & { shot: Shot }

const ZONES: { label: string; has: (s: Shot) => boolean }[] = [
  { label: 'Layups & dunks', has: (s) => s.close },
  { label: 'Other twos', has: (s) => s.points === 2 && !s.close },
  { label: 'Threes', has: (s) => s.points === 3 },
]

export function ShotChart({ s }: { s: GameSummary }) {
  const g = s.game
  const [side, setSide] = useChoice('team', ['away', 'home'])
  const home = side === 'home'
  const [player, setPlayer] = useState('all')
  const [picked, setPicked] = useState<string | null>(null)

  const team = home ? g.home : g.away
  const all = s.plays.filter((p): p is Attempt => p.shot != null)
  if (!all.length) {
    return <p className="quiet">{s.plays.length ? 'ESPN has no shot locations for this game.' : 'No shots yet.'}</p>
  }

  const mine = all.filter((p) => p.teamId === team.id)
  const shooters = (s.boxes[team.id]?.players ?? []).filter((b) => mine.some((p) => p.shot.playerId === b.id))
  const shots = player === 'all' ? mine : mine.filter((p) => p.shot.playerId === player)
  const selected = shots.find((p) => p.id === picked)
  const far = shots.filter((p) => p.shot.y > DEPTH).length

  const pick = (id: string) => setPicked((now) => (now === id ? null : id))

  return (
    <>
      <div className="controls shot-controls">
        <Segmented
          label="Team"
          options={[
            { value: false, label: g.away.name },
            { value: true, label: g.home.name },
          ]}
          value={home}
          onChange={(v) => {
            setSide(v ? 'home' : 'away')
            setPlayer('all')
            setPicked(null)
          }}
        />
        <Menu
          items={[{ value: 'all', label: 'All players' }, ...shooters.map((b) => ({ value: b.id, label: b.name }))]}
          value={player}
          onChange={(v) => {
            setPlayer(v)
            setPicked(null)
          }}
          label="Player"
          className="glass glass-pill"
        >
          {shooters.find((b) => b.id === player)?.name ?? 'All players'}
          <ChevronUpDown className="updown" />
        </Menu>
      </div>
      <section className="card shots tinted" style={teamTint(team.id, team.color)}>
        <div className="shot-zones">
          {ZONES.map((z) => {
            const taken = shots.filter((p) => z.has(p.shot))
            const made = taken.filter((p) => p.shot.made).length
            return (
              <div key={z.label} className="outlook-stat">
                <span className="outlook-value num">
                  {made}–{taken.length}
                  {taken.length > 0 && <small> {Math.round((made / taken.length) * 100)}%</small>}
                </span>
                <span className="outlook-label">{z.label}</span>
              </div>
            )
          })}
        </div>
        <svg className="court" viewBox={`-0.5 ${BASELINE - 0.5} 51 ${DEPTH - BASELINE + 1}`} role="group" aria-label={`${team.name} shot chart`}>
          <g className="court-lines" aria-hidden>
            <path d={`M0,${DEPTH}V${BASELINE}H50V${DEPTH}`} />
            <path d={`M19,${BASELINE}V13.75H31V${BASELINE}`} />
            <circle cx="25" cy="13.75" r="6" />
            <path d="M21,-1.25V0A4,4 0 0 0 29,0V-1.25" />
            <path d={`M${25 - CORNER},${BASELINE}V${ARC_START}A${ARC},${ARC} 0 0 0 ${25 + CORNER},${ARC_START}V${BASELINE}`} />
            <path d="M22,-1.25H28" />
            <circle className="rim" cx="25" cy="0" r="0.75" />
          </g>
          {/* Misses first, so makes sit on top where shots overlap. */}
          {[...shots]
            .filter((p) => p.shot.y <= DEPTH)
            .sort((a, b) => Number(a.shot.made) - Number(b.shot.made))
            .map((p) => (
              <circle
                key={p.id}
                className={`shot ${p.shot.made ? 'made' : 'missed'} ${p.id === picked ? 'picked' : ''}`}
                cx={p.shot.x}
                cy={p.shot.y}
                r="0.8"
                role="button"
                tabIndex={0}
                aria-label={p.text}
                aria-pressed={p.id === picked}
                onClick={() => pick(p.id)}
                onKeyDown={(e: KeyboardEvent) => {
                  if (e.key !== 'Enter' && e.key !== ' ') return
                  e.preventDefault()
                  pick(p.id)
                }}
              >
                <title>{p.text}</title>
              </circle>
            ))}
        </svg>
        <div className="shot-foot">
          <span className="shot-key made">Made</span>
          <span className="shot-key missed">Missed</span>
          <span className="shot-note" aria-live="polite">
            {selected
              ? `${selected.period} ${selected.clock} · ${selected.text}`
              : far > 0
                ? `Tap a shot for the play. ${far} longer heave${far === 1 ? '' : 's'} not drawn.`
                : 'Tap a shot for the play.'}
          </span>
        </div>
      </section>
    </>
  )
}
