/* Torvik's player stats, and how each player ranks among D-I regulars. */

import { teamsById } from './directory'

export interface PlayerStats {
  pid: string
  /** ESPN's id; empty when the player couldn't be matched. */
  id: string
  name: string
  team: string
  conf: string
  year: string
  height: string
  role: string
  gp: number
  /** Share of the team's minutes played, 0 to 100. */
  minPct: number
  mpg: number
  values: Record<StatKey, number | null>
}

export type StatKey =
  | 'bpm' | 'obpm' | 'dbpm' | 'ppg' | 'rpg' | 'apg' | 'usg' | 'ortg' | 'ts' | 'efg' | 'rim' | 'three' | 'ft'
  | 'ast' | 'to' | 'orb' | 'drb' | 'stl' | 'blk'

export interface Stat {
  label: string
  short: string
  about: string
  percent?: boolean
  signed?: boolean
  /** Lower values are better. */
  low?: boolean
  /** Says how a player is used, not how well. */
  neutral?: boolean
}

export const STATS: Record<StatKey, Stat> = {
  bpm: { label: 'Box plus/minus', short: 'BPM', about: 'Points better than an average D-I player per 100 possessions', signed: true },
  obpm: { label: 'Offensive BPM', short: 'OBPM', about: 'The offensive part of box plus/minus', signed: true },
  dbpm: { label: 'Defensive BPM', short: 'DBPM', about: 'The defensive part of box plus/minus', signed: true },
  ppg: { label: 'Points per game', short: 'PTS', about: 'Points per game' },
  rpg: { label: 'Rebounds per game', short: 'REB', about: 'Rebounds per game' },
  apg: { label: 'Assists per game', short: 'AST', about: 'Assists per game' },
  usg: { label: 'Usage', short: 'USG', about: 'Share of team possessions used while on the floor', percent: true, neutral: true },
  ortg: { label: 'Offensive rating', short: 'ORtg', about: 'Points produced per 100 possessions used' },
  ts: { label: 'True shooting', short: 'TS%', about: 'Scoring efficiency, counting threes and free throws', percent: true },
  efg: { label: 'Effective FG', short: 'eFG%', about: 'Field goal percentage, with threes worth 1.5 times as much', percent: true },
  rim: { label: 'At the rim', short: 'Rim%', about: 'Shooting percentage at the rim', percent: true },
  three: { label: '3-point', short: '3P%', about: 'Three-point percentage', percent: true },
  ft: { label: 'Free throws', short: 'FT%', about: 'Free throw percentage', percent: true },
  ast: { label: 'Assist rate', short: 'AST%', about: 'Share of teammates’ baskets assisted while on the floor', percent: true },
  to: { label: 'Turnover rate', short: 'TO%', about: 'Turnovers per 100 possessions used; lower is better', percent: true, low: true },
  orb: { label: 'Off. rebounding', short: 'ORB%', about: 'Share of available offensive rebounds grabbed', percent: true },
  drb: { label: 'Def. rebounding', short: 'DRB%', about: 'Share of available defensive rebounds grabbed', percent: true },
  stl: { label: 'Steal rate', short: 'STL%', about: 'Share of opponent possessions ending in a steal by the player', percent: true },
  blk: { label: 'Block rate', short: 'BLK%', about: 'Share of opponent two-point shots blocked', percent: true },
}

export const STAT_GROUPS: { name: string; stats: StatKey[] }[] = [
  { name: 'Impact', stats: ['bpm', 'obpm', 'dbpm'] },
  { name: 'Scoring', stats: ['usg', 'ts', 'rim', 'three', 'ft'] },
  { name: 'Playmaking', stats: ['ast', 'to'] },
  { name: 'Rebounding & defense', stats: ['orb', 'drb', 'stl', 'blk'] },
]

export const formatStat = (key: StatKey, v: number | null): string => {
  if (v == null) return '–'
  const s = STATS[key]
  if (s.signed) return v > 0 ? `+${v.toFixed(1)}` : v < 0 ? `−${Math.abs(v).toFixed(1)}` : '0.0'
  return v.toFixed(1) + (s.percent ? '%' : '')
}

/** Percentiles compare players with at least this share of their team's minutes. */
export const REGULAR = 25
/** Shooting numbers need this many attempts per game to be ranked. */
const ATTEMPTS = 1.5

export const POSITIONS: Record<string, string[]> = {
  Guards: ['Pure PG', 'Scoring PG', 'Combo G'],
  Wings: ['Wing G', 'Wing F'],
  Bigs: ['Stretch 4', 'PF/C', 'C'],
}

const CONFERENCES: Record<string, string> = {
  A10: 'Atlantic 10', AE: 'America East', Amer: 'American', B10: 'Big Ten', B12: 'Big 12', BE: 'Big East', BSky: 'Big Sky',
  BSth: 'Big South', BW: 'Big West', CUSA: 'Conference USA', Horz: 'Horizon League', Ivy: 'Ivy League', MVC: 'Missouri Valley',
  MWC: 'Mountain West', Metro: 'MAAC', OVC: 'Ohio Valley', P12: 'Pac-12', Pat: 'Patriot League', SB: 'Sun Belt', SC: 'SoCon',
  Slnd: 'Southland', Sum: 'Summit League',
}
export const conferenceName = (abbr: string) => CONFERENCES[abbr] ?? abbr

export interface PlayerFeed {
  season: number
  updatedAt: string
  players: PlayerStats[]
  byId: Map<string, PlayerStats>
  /** Where a player ranks in a stat, 1 to 99 with 99 best; null when unranked. */
  percentile: (p: PlayerStats, key: StatKey) => number | null
}

type Raw = { season: number; updatedAt: string; columns: string[]; players: (string | number | null)[][] }

export function parsePlayers(raw: Raw): PlayerFeed {
  if (!Array.isArray(raw.players) || !Array.isArray(raw.columns) || !Number.isFinite(Date.parse(raw.updatedAt))) throw new Error('Invalid player feed')
  const at = new Map(raw.columns.map((c, i) => [c, i]))
  const attempts = new Map<PlayerStats, Partial<Record<StatKey, number>>>()

  const players = raw.players.map((row) => {
    const text = (c: string) => String(row[at.get(c) ?? -1] ?? '')
    const num = (c: string) => {
      const v = row[at.get(c) ?? -1]
      return typeof v === 'number' ? v : null
    }
    const share = (made: string, tried: string) => {
      const n = num(tried)
      return n ? ((num(made) ?? 0) / n) * 100 : null
    }
    const values = {} as Record<StatKey, number | null>
    for (const key of Object.keys(STATS) as StatKey[]) values[key] = num(key)
    values.rim = share('rimm', 'rima')
    values.three = share('tpm', 'tpa')
    values.ft = share('ftm', 'fta')
    const p: PlayerStats = {
      pid: text('pid'), id: text('id'), name: text('name'), team: text('team'), conf: text('conf'),
      year: text('year'), height: text('height'), role: text('role'),
      gp: num('gp') ?? 0, minPct: num('minPct') ?? 0, mpg: num('mpg') ?? 0, values,
    }
    const shots = (num('twoa') ?? 0) + (num('tpa') ?? 0)
    // True shooting also counts free throws, at a bit under half a shot each.
    attempts.set(p, { efg: shots, ts: shots + 0.475 * (num('fta') ?? 0), rim: num('rima') ?? 0, three: num('tpa') ?? 0, ft: num('fta') ?? 0 })
    return p
  })

  const ranked = (p: PlayerStats, key: StatKey) => {
    const tried = attempts.get(p)?.[key]
    return p.minPct >= REGULAR && p.values[key] != null && (tried == null || tried >= ATTEMPTS * p.gp)
  }
  const sorted = new Map<StatKey, number[]>()
  const valuesFor = (key: StatKey) => {
    let list = sorted.get(key)
    if (!list) sorted.set(key, (list = players.filter((p) => ranked(p, key)).map((p) => p.values[key]!).sort((a, b) => a - b)))
    return list
  }
  /** How many sorted values come before `v`, or before and including it. */
  const count = (list: number[], v: number, including: boolean) => {
    let lo = 0
    let hi = list.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (list[mid] < v || (including && list[mid] === v)) lo = mid + 1
      else hi = mid
    }
    return lo
  }

  return {
    season: raw.season,
    updatedAt: raw.updatedAt,
    players,
    byId: new Map(players.filter((p) => p.id).map((p) => [p.id, p])),
    percentile: (p, key) => {
      if (!ranked(p, key)) return null
      const list = valuesFor(key)
      const v = p.values[key]!
      const below = (count(list, v, false) + count(list, v, true)) / 2 / list.length
      return Math.min(99, Math.max(1, Math.round((STATS[key].low ? 1 - below : below) * 100)))
    },
  }
}

export async function playerFeed(): Promise<PlayerFeed> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/players.json`, { cache: 'no-cache' })
  if (!response.ok) throw new Error('Player stats unavailable')
  return parsePlayers(await response.json())
}

/** Whoever has the better number, or null when it's a tie, says nothing about quality, or either player is unranked. */
export function better(feed: PlayerFeed, a: PlayerStats, b: PlayerStats, key: StatKey): PlayerStats | null {
  const { neutral, low } = STATS[key]
  if (neutral || feed.percentile(a, key) == null || feed.percentile(b, key) == null) return null
  // Compare what's shown, so two equal-looking numbers never have a winner.
  const x = Number(a.values[key]!.toFixed(1))
  const y = Number(b.values[key]!.toFixed(1))
  return x === y ? null : x > y !== !!low ? a : b
}

const fold = (s: string) => s.normalize('NFD').replace(/[^a-z0-9 ]/gi, '').toLowerCase()

/** Players whose name and team contain every word typed, ignoring accents and punctuation. */
export function findPlayers(players: PlayerStats[], query: string): PlayerStats[] {
  const words = fold(query).split(' ').filter(Boolean)
  return words.length ? players.filter((p) => {
    const text = fold(`${p.name} ${teamsById.get(p.team)?.full ?? ''}`)
    return words.every((w) => text.includes(w))
  }) : []
}

export const headshotURL = (p: PlayerStats) => (p.id ? `https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/${p.id}.png` : null)

/** Five steps from poor to elite, for coloring a percentile. */
export const tier = (pct: number, key: StatKey) =>
  STATS[key].neutral ? 'neutral' : pct < 15 ? 'poor' : pct < 40 ? 'below' : pct <= 60 ? 'average' : pct <= 85 ? 'above' : 'elite'
