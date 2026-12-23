import type { Game } from './espn'

/* Our own ratings and picks. The "Update ratings" workflow publishes them to the ratings-data branch. */

export const FEED: string = import.meta.env.VITE_RATINGS_URL ?? 'https://raw.githubusercontent.com/bowser575/cbb-scores/ratings-data/ratings.json'

export interface ModelTeam {
  id: string
  rank: number
  /** Places gained in the last week. */
  change: number
  off: number
  def: number
  /** Points better than an average D-I team per 100 possessions. */
  net: number
  tempo: number
  wins: number
  losses: number
  /** ESPN conference ID. */
  conf: string
}

/** Home score, away score, home win chance. */
type Forecast = [number, number, number]

export interface ModelGame {
  id: string
  /** Eastern game date, YYYY-MM-DD. */
  day: string
  tip: string | null
  home: string
  away: string
  neutral: boolean
  ours: Forecast
  torvik: Forecast | null
}

export interface ModelRecord {
  games: number
  since?: string
  through?: string
  /** Average miss on the margin, in points. */
  ours?: number
  torvik?: number
}

/** Our projection for one game. */
export interface Projection {
  home: string
  homeScore: number
  awayScore: number
  homeChance: number
}

export interface ModelFeed {
  /** The year the season ends. */
  season: number
  updatedAt: string
  /** Date of the last results counted, YYYY-MM-DD. */
  through: string
  teams: ModelTeam[]
  games: ModelGame[]
  /** Every game left this season, and past games with a pick saved before tip-off, by ESPN game ID. */
  projections: Map<string, Projection>
  record: ModelRecord
}

export function parseModel(raw: any): ModelFeed {
  if (!Array.isArray(raw?.teams) || !Array.isArray(raw.columns) || !Array.isArray(raw.games) || !Number.isFinite(Date.parse(raw.updatedAt))) {
    throw new Error('Invalid ratings feed')
  }
  return {
    season: raw.season,
    updatedAt: raw.updatedAt,
    through: raw.through,
    teams: raw.teams.map((row: number[]) => {
      const team = Object.fromEntries(raw.columns.map((c: string, i: number) => [c, row[i]]))
      return { ...team, id: String(team.id), conf: String(team.conf ?? '') } as ModelTeam
    }),
    games: raw.games.map((g: any) => ({ ...g, id: String(g.id), home: String(g.home), away: String(g.away) })),
    projections: new Map(
      (raw.projections ?? []).map(([id, home, homeScore, awayScore, homeChance]: number[]) => [String(id), { home: String(home), homeScore, awayScore, homeChance }]),
    ),
    record: raw.record ?? { games: 0 },
  }
}

export async function modelFeed(): Promise<ModelFeed> {
  const response = await fetch(FEED, { cache: 'no-cache' })
  if (!response.ok) throw new Error('Ratings unavailable')
  return parseModel(await response.json())
}

/** Who is favored, by how much, and their chance. */
export function favorite(game: ModelGame, [home, away, chance]: Forecast) {
  const margin = home - away
  return { id: margin >= 0 ? game.home : game.away, by: Math.abs(margin), chance: margin >= 0 ? chance : 1 - chance }
}

/** Our projection of a game from one team's side. */
export function projectionFor(game: Game, teamId: string, feed?: ModelFeed) {
  const p = feed?.projections.get(game.id)
  if (!p) return null
  return p.home === teamId
    ? { chance: p.homeChance, score: Math.round(p.homeScore), oppScore: Math.round(p.awayScore) }
    : { chance: 1 - p.homeChance, score: Math.round(p.awayScore), oppScore: Math.round(p.homeScore) }
}

/** Conferences from best to worst by their teams' average net rating. */
export function rankConferences(feed: ModelFeed) {
  const groups = new Map<string, number[]>()
  for (const { conf, net } of feed.teams) if (conf) groups.set(conf, [...(groups.get(conf) ?? []), net])
  return [...groups]
    .map(([id, nets]) => ({ id, teams: nets.length, net: nets.reduce((a, b) => a + b, 0) / nets.length }))
    .sort((a, b) => b.net - a.net)
}

/** A team's ratings with its national rank in each. */
export function teamRating(feed: ModelFeed, id: string) {
  const team = feed.teams.find((t) => t.id === id)
  if (!team) return null
  return {
    ...team,
    offRank: 1 + feed.teams.filter((t) => t.off > team.off).length,
    defRank: 1 + feed.teams.filter((t) => t.def < team.def).length,
    tempoRank: 1 + feed.teams.filter((t) => t.tempo > team.tempo).length,
  }
}

/** Wins so far plus our win chance in every game left. Called-off games count for nothing. */
export function projectRecord(games: Game[], teamId: string, feed: ModelFeed) {
  let wins = 0
  let losses = 0
  let expected = 0
  let left = 0
  let unknown = 0
  for (const g of games) {
    if (g.state === 'off') continue
    if (g.state === 'final') {
      if ((g.home.id === teamId ? g.home : g.away).winner) wins++
      else losses++
      continue
    }
    const p = projectionFor(g, teamId, feed)
    if (p) {
      expected += p.chance
      left++
    } else unknown++
  }
  const projWins = Math.round(wins + expected)
  return { wins, losses, left, unknown, projWins, projLosses: wins + losses + left - projWins }
}

/** Average efficiency and tempo across D-I. The offensive and defensive averages differ by about half a point, so use the middle. */
export function averages({ teams }: ModelFeed) {
  const mean = (key: 'off' | 'def' | 'tempo') => teams.reduce((sum, t) => sum + t[key], 0) / teams.length
  return { efficiency: (mean('off') + mean('def')) / 2, tempo: mean('tempo') }
}

export const signed = (v: number) => (v < 0 ? `−${Math.abs(v).toFixed(1)}` : `+${v.toFixed(1)}`)
