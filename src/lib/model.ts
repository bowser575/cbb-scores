/* Our own ratings and picks. The "Update ratings" workflow publishes them to the ratings-data branch. */

const FEED: string = import.meta.env.VITE_RATINGS_URL ?? 'https://raw.githubusercontent.com/bowser575/cbb-scores/ratings-data/ratings.json'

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

export interface ModelFeed {
  updatedAt: string
  /** Date of the last results counted, YYYY-MM-DD. */
  through: string
  teams: ModelTeam[]
  games: ModelGame[]
  record: ModelRecord
}

export function parseModel(raw: any): ModelFeed {
  if (!Array.isArray(raw?.teams) || !Array.isArray(raw.columns) || !Array.isArray(raw.games) || !Number.isFinite(Date.parse(raw.updatedAt))) {
    throw new Error('Invalid ratings feed')
  }
  return {
    updatedAt: raw.updatedAt,
    through: raw.through,
    teams: raw.teams.map((row: number[]) => {
      const team = Object.fromEntries(raw.columns.map((c: string, i: number) => [c, row[i]]))
      return { ...team, id: String(team.id) } as ModelTeam
    }),
    games: raw.games.map((g: any) => ({ ...g, id: String(g.id), home: String(g.home), away: String(g.away) })),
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
