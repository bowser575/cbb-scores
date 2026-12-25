/* Advanced player stats (scripts/refresh-players.py), and how each player ranks among D-I regulars. */

import { teamsById } from './directory'

export interface PlayerStats {
  /** ESPN's id. */
  id: string
  name: string
  team: string
  conf: string
  year: string
  height: string
  /** Guard, Forward or Center; empty when ESPN doesn't say. */
  role: string
  gp: number
  /** Share of the team's minutes played, 0 to 100. */
  minPct: number
  mpg: number
  values: Record<StatKey, number | null>
}

export type StatKey =
  | 'bpm' | 'obpm' | 'dbpm' | 'ppg' | 'rpg' | 'apg' | 'usg' | 'ortg' | 'ts' | 'efg' | 'rim' | 'three' | 'ft'
  | 'ast' | 'to' | 'orb' | 'drb' | 'stl' | 'blk' | 'tries' | 'mpg' | 'height'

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
  tries: { label: '3-point attempts', short: '3PA', about: 'Three-pointers tried per game', neutral: true },
  mpg: { label: 'Minutes per game', short: 'MIN', about: 'Minutes per game', neutral: true },
  height: { label: 'Height', short: 'HT', about: 'Listed height', neutral: true },
}

export const STAT_GROUPS: { name: string; stats: StatKey[] }[] = [
  { name: 'Impact', stats: ['bpm', 'obpm', 'dbpm'] },
  { name: 'Scoring', stats: ['usg', 'ts', 'rim', 'three', 'ft'] },
  { name: 'Playmaking', stats: ['ast', 'to'] },
  { name: 'Rebounding & defense', stats: ['orb', 'drb', 'stl', 'blk'] },
]

/** The stats two players are compared on, in the order they're listed. */
export const COMPARED: { name: string; stats: StatKey[] }[] = [{ name: 'Per game', stats: ['ppg', 'rpg', 'apg'] }, ...STAT_GROUPS]
export const comparedLabel = (key: StatKey) => STATS[key].label.replace(' per game', '')

export const formatStat = (key: StatKey, v: number | null): string => {
  if (v == null) return '–'
  const s = STATS[key]
  if (key === 'height') return `${Math.floor(v / 12)}'${v % 12}"`
  if (s.signed) return v > 0 ? `+${v.toFixed(1)}` : v < 0 ? `−${Math.abs(v).toFixed(1)}` : '0.0'
  return v.toFixed(1) + (s.percent ? '%' : '')
}

/** Percentiles compare players with at least this share of their team's minutes. */
export const REGULAR = 25
/** Shooting numbers need this many attempts per game to be ranked. */
const ATTEMPTS = 1.5

/** SportsDataverse's conference ids. */
const CONFERENCES: Record<string, string> = {
  acc: 'ACC', 'america-east': 'America East', american: 'American', asun: 'Atlantic Sun', 'atlantic-10': 'Atlantic 10', 'big-12': 'Big 12',
  'big-east': 'Big East', 'big-sky': 'Big Sky', 'big-south': 'Big South', 'big-ten': 'Big Ten', 'big-west': 'Big West', caa: 'CAA',
  cusa: 'Conference USA', horizon: 'Horizon League', ivy: 'Ivy League', maac: 'MAAC', mac: 'MAC', meac: 'MEAC', 'mountain-west': 'Mountain West',
  mvc: 'Missouri Valley', nec: 'NEC', ovc: 'Ohio Valley', 'pac-12': 'Pac-12', patriot: 'Patriot League', sec: 'SEC', socon: 'SoCon',
  southland: 'Southland', summit: 'Summit League', 'sun-belt': 'Sun Belt', swac: 'SWAC', uac: 'UAC', wac: 'UAC', wcc: 'WCC',
}
export const conferenceName = (id: string) => CONFERENCES[id] ?? id

export interface PlayerFeed {
  season: number
  /** Date of the last games counted, YYYY-MM-DD. */
  through: string
  players: PlayerStats[]
  byId: Map<string, PlayerStats>
  /** Where a player ranks in a stat, 1 to 99 with 99 best; null when unranked. */
  percentile: (p: PlayerStats, key: StatKey) => number | null
  /** Every ranked player's value, lowest first. */
  ranked: (key: StatKey) => readonly number[]
  /** The value that a share of ranked players, 0 to 1, fall below. */
  quantile: (key: StatKey, share: number) => number
}

type Raw = { season: number; through: string; columns: string[]; players: (string | number | null)[][] }

export function parsePlayers(raw: Raw): PlayerFeed {
  if (!Array.isArray(raw.players) || !Array.isArray(raw.columns) || !Number.isFinite(Date.parse(raw.through))) throw new Error('Invalid player feed')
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
    const games = num('gp')
    values.tries = games ? (num('tpa') ?? 0) / games : null
    const [, feet, inches] = /^(\d)-(\d+)$/.exec(text('height')) ?? []
    values.height = feet ? Number(feet) * 12 + Number(inches) : null
    const p: PlayerStats = {
      id: text('id'), name: text('name'), team: text('team'), conf: text('conf'),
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
    through: raw.through,
    players,
    byId: new Map(players.map((p) => [p.id, p])),
    ranked: valuesFor,
    quantile: (key, share) => {
      const list = valuesFor(key)
      return list[Math.round(share * (list.length - 1))] ?? 0
    },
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

export const fold = (s: string) => s.normalize('NFD').replace(/[^a-z0-9 ]/gi, '').toLowerCase()

/** Players whose name and team contain every word typed, ignoring accents and punctuation. */
export function findPlayers(players: PlayerStats[], query: string): PlayerStats[] {
  const words = fold(query).split(' ').filter(Boolean)
  return words.length ? players.filter((p) => {
    const text = fold(`${p.name} ${teamsById.get(p.team)?.full ?? ''}`)
    return words.every((w) => text.includes(w))
  }) : []
}

/* ---------- filtering ---------- */

/** A limit on one stat: at least or at most a value. */
export interface Rule {
  key: StatKey
  op: 'min' | 'max'
  value: number
}

export interface PlayerSearch {
  rules: Rule[]
  /** A role, class year or conference; empty for any. A conference can also be `power` or `other`. */
  role: string
  year: string
  conf: string
  /** Lowest share of the team's minutes. */
  minutes: number
  query: string
  sort: StatKey
  /** Worst first. */
  flip: boolean
}

export const MINUTES = [REGULAR, 50, 70]
export const DEFAULT_SEARCH: PlayerSearch = { rules: [], role: '', year: '', conf: '', minutes: 50, query: '', sort: 'bpm', flip: false }

const POWER = new Set(['acc', 'big-12', 'big-east', 'big-ten', 'sec'])

/**
 * Players who pass every filter, best first in the sorted stat. A stat a player isn't ranked in, usually for
 * too few attempts, can't pass a limit on it and sorts last.
 */
export function searchPlayers(feed: PlayerFeed, s: PlayerSearch): PlayerStats[] {
  const passes = (p: PlayerStats, { key, op, value }: Rule) => {
    if (feed.percentile(p, key) == null) return false
    // Compare what's shown, so 59.96 counts as the 60.0 on screen.
    const v = Number(p.values[key]!.toFixed(1))
    return op === 'min' ? v >= value : v <= value
  }
  const found = (s.query.trim() ? findPlayers(feed.players, s.query) : feed.players).filter((p) =>
    p.minPct >= s.minutes
    && (!s.role || p.role === s.role)
    && (!s.year || p.year === s.year)
    && (!s.conf || (s.conf === 'power' ? POWER.has(p.conf) : s.conf === 'other' ? !POWER.has(p.conf) : p.conf === s.conf))
    && s.rules.every((r) => passes(p, r)))
  const sign = !!STATS[s.sort].low === s.flip ? -1 : 1
  const ranked = (p: PlayerStats) => feed.percentile(p, s.sort) != null
  return found.sort((a, b) =>
    Number(ranked(b)) - Number(ranked(a))
    || (ranked(a) ? sign * (a.values[s.sort]! - b.values[s.sort]!) : 0)
    || b.minPct - a.minPct)
}

/** Filters as an address, leaving out whatever is at its default: `min=ts_60&max=to_15&role=Guard`. */
export function writeSearch(s: PlayerSearch): URLSearchParams {
  const params = new URLSearchParams()
  for (const r of s.rules) params.append(r.op, `${r.key}_${r.value}`)
  for (const key of ['role', 'year', 'conf', 'minutes', 'query', 'sort'] as const) {
    if (s[key] !== DEFAULT_SEARCH[key]) params.set(key, String(s[key]))
  }
  if (s.flip) params.set('flip', '1')
  return params
}

/** Reads an address back, skipping anything that doesn't make sense. */
export function readSearch(params: URLSearchParams): PlayerSearch {
  const isStat = (key: string): key is StatKey => Object.hasOwn(STATS, key)
  const rules: Rule[] = []
  for (const [op, raw] of params) {
    if (op !== 'min' && op !== 'max') continue
    const [key, number] = raw.split('_')
    const value = Number(number)
    if (isStat(key) && number && Number.isFinite(value)) rules.push({ key, op, value })
  }
  const sort = params.get('sort') ?? ''
  const minutes = Number(params.get('minutes'))
  return {
    rules,
    role: params.get('role') ?? '',
    year: params.get('year') ?? '',
    conf: params.get('conf') ?? '',
    minutes: MINUTES.includes(minutes) ? minutes : DEFAULT_SEARCH.minutes,
    query: params.get('query') ?? '',
    sort: isStat(sort) ? sort : DEFAULT_SEARCH.sort,
    flip: params.get('flip') === '1',
  }
}

export const headshotURL = (p: PlayerStats) => `https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/${p.id}.png`
/** The same photo shrunk for lists. */
export const thumbnailURL = (p: PlayerStats) => `https://a.espncdn.com/combiner/i?img=/i/headshots/mens-college-basketball/players/full/${p.id}.png&w=140&h=102`

/** Noon keeps the date the same in every time zone. */
export const throughDate = (feed: PlayerFeed) => new Date(`${feed.through}T12:00:00`)

/** Five steps from poor to elite, for coloring a percentile. */
export const tier = (pct: number, key: StatKey) =>
  STATS[key].neutral ? 'neutral' : pct < 15 ? 'poor' : pct < 40 ? 'below' : pct <= 60 ? 'average' : pct <= 85 ? 'above' : 'elite'
