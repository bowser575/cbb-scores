import type { Game } from './espn'

/** Torvik's adjusted efficiencies: points per 100 possessions against an average D-I team. */
export interface Rating {
  rank: number
  adjOE: number
  adjOERank: number
  adjDE: number
  adjDERank: number
  barthag: number
  tempo: number
}

export interface TorvikFeed {
  season?: number
  updatedAt: string
  ratings?: Record<string, Rating>
}

export async function torvikRatings(): Promise<TorvikFeed> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/torvik.json`, { cache: 'no-cache' })
  if (!response.ok) throw new Error('Torvik ratings unavailable')
  const feed = await response.json()
  if (!Number.isFinite(Date.parse(feed.updatedAt))) throw new Error('Invalid Torvik feed')
  return feed
}

/* ---------- win probability ---------- */

/** Standard deviation of a college game's final margin around its expected margin, in points. */
const MARGIN_SD = 11

/**
 * How fast the pregame edge and the uncertainty fade as the game runs out. Steady scoring would make
 * both 1; real leads are less safe than that, because games tighten and teams foul late. Fitted on
 * 4,759 games from 2025–26 with closing lines, and checked on 2026–27 games.
 */
const EDGE_FADE = 0.7
const VARIANCE_FADE = 0.7

const normal = (z: number) => {
  // Abramowitz–Stegun 7.1.26 erf approximation; accurate to ~1e-7, plenty for a percentage.
  const x = Math.abs(z) / Math.SQRT2
  const t = 1 / (1 + 0.3275911 * x)
  const erf = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x)
  return z >= 0 ? (1 + erf) / 2 : (1 - erf) / 2
}

/** Inverse of `normal`, by bisection: only called once per game. */
const inverseNormal = (p: number) => {
  let lo = -8
  let hi = 8
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2
    if (normal(mid) < p) lo = mid
    else hi = mid
  }
  return (lo + hi) / 2
}

/** A chance as a whole percent, without rounding a long shot to a flat 0% or 100%. */
export const formatChance = (p: number) => (p < 0.005 ? '<1%' : p > 0.995 ? '>99%' : `${Math.round(p * 100)}%`)

/** The home team's pregame chance: our model's when it has the game, else implied by the betting line. */
export function pregameHomeChance(game: Game, ours?: number): { chance: number; source: 'model' | 'line' } | null {
  if (ours != null) return { chance: ours, source: 'model' }
  const spread = game.odds?.spread
  if (spread != null) return { chance: normal(-spread / MARGIN_SD), source: 'line' }
  return null
}

/**
 * The home team's chance to win with `secondsLeft` to play (regulation is 2400) and a `lead` for home.
 * The pregame chance is turned into an expected margin, of which a shrinking share is still to come,
 * and the uncertainty shrinks along with the time left.
 */
export function liveHomeChance(pregame: number, lead: number, secondsLeft: number): number {
  const share = Math.max(0, secondsLeft) / 2400
  if (share === 0) return lead > 0 ? 1 : lead < 0 ? 0 : 0.5
  const expected = MARGIN_SD * inverseNormal(Math.min(0.999, Math.max(0.001, pregame)))
  return normal((lead + expected * share ** EDGE_FADE) / (MARGIN_SD * Math.sqrt(share ** VARIANCE_FADE)))
}
