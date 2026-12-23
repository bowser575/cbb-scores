/* Season team stats (ratings/team_stats.py), published beside the ratings. */

/** Offense is what the team does; defense is what its opponents do against it. */
export type Side = 'offense' | 'defense'

export interface TeamStat {
  key: string
  label: string
  /** 'high' or 'low' is better for an offense, and the reverse for a defense. Without it, the stat only describes style. */
  good?: 'high' | 'low'
}

export const TEAM_STAT_GROUPS: { name: string; unit?: string; stats: TeamStat[] }[] = [
  {
    name: 'Four factors',
    stats: [
      { key: 'efg', label: 'Effective FG%', good: 'high' },
      { key: 'to', label: 'Turnover %', good: 'low' },
      { key: 'orb', label: 'Off. rebound %', good: 'high' },
      { key: 'ftr', label: 'FT rate', good: 'high' },
    ],
  },
  {
    name: 'Shooting',
    stats: [
      { key: 'three', label: '3-point %', good: 'high' },
      { key: 'two', label: '2-point %', good: 'high' },
      { key: 'rim', label: 'At the rim %', good: 'high' },
      { key: 'mid', label: 'Mid-range %', good: 'high' },
      { key: 'ft', label: 'Free throw %', good: 'high' },
      { key: 'blk', label: 'Block %', good: 'low' },
      { key: 'stl', label: 'Steal %', good: 'low' },
    ],
  },
  {
    name: 'Situations',
    unit: 'effective FG%',
    stats: [
      { key: 'fast', label: 'Fast break', good: 'high' },
      { key: 'half', label: 'Half court', good: 'high' },
      { key: 'second', label: '2nd chance', good: 'high' },
      { key: 'offTo', label: 'Off turnovers', good: 'high' },
    ],
  },
  {
    name: 'Shot selection',
    unit: '% of shots',
    stats: [
      { key: 'threeRate', label: '3-pointers' },
      { key: 'rimRate', label: 'At the rim' },
      { key: 'midRate', label: 'Mid-range' },
      { key: 'fastRate', label: 'Fast breaks' },
    ],
  },
  {
    name: 'Scoring',
    unit: '% of points',
    stats: [
      { key: 'pts3', label: '3-pointers' },
      { key: 'pts2', label: '2-pointers' },
      { key: 'ptsFt', label: 'Free throws' },
    ],
  },
  { name: 'Passing', unit: '% of baskets', stats: [{ key: 'ast', label: 'Assisted' }] },
]

interface TeamLine {
  games: number
  /** Average opponent's net rating. */
  schedule: number
  offense: (number | null)[]
  defense: (number | null)[]
}

export interface TeamStatsFeed {
  season: number
  /** Date of the last games counted, YYYY-MM-DD. */
  through: string
  keys: string[]
  average: (number | null)[]
  teams: Map<string, TeamLine>
}

export function parseTeamStats(raw: any): TeamStatsFeed {
  if (!Array.isArray(raw?.keys) || !Array.isArray(raw.teams) || !Array.isArray(raw.average)) throw new Error('Invalid team stats')
  return {
    season: raw.season,
    through: raw.through,
    keys: raw.keys,
    average: raw.average,
    teams: new Map(raw.teams.map(([id, games, schedule, offense, defense]: any[]) => [String(id), { games, schedule, offense, defense }])),
  }
}

export interface Ranked {
  value: number
  rank: number
  /** Teams ranked. */
  of: number
}

/** A value's place among all teams'. Ties share the better place. */
export function rankIn(values: (number | null)[], value: number, best: 'high' | 'low'): Ranked {
  const known = values.filter((v): v is number => v != null)
  return { value, rank: 1 + known.filter((v) => (best === 'high' ? v > value : v < value)).length, of: known.length }
}

/** One stat for a team. First is best, or the most when the stat only describes style. */
export function teamStat(feed: TeamStatsFeed, id: string, { key, good }: TeamStat, side: Side): Ranked | null {
  const at = feed.keys.indexOf(key)
  const value = feed.teams.get(id)?.[side][at]
  if (value == null) return null
  const best = !good || (good === 'high') === (side === 'offense') ? 'high' : 'low'
  return rankIn([...feed.teams.values()].map((t) => t[side][at]), value, best)
}

/** Where a rank falls, from poor to elite, in the same five steps as player percentiles. */
export function rankTier({ rank, of }: Ranked) {
  const pct = of > 1 ? 100 * (1 - (rank - 1) / (of - 1)) : 50
  return pct < 15 ? 'poor' : pct < 40 ? 'below' : pct <= 60 ? 'average' : pct <= 85 ? 'above' : 'elite'
}
