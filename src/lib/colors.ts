import type { CSSProperties } from 'react'
import { teamsById } from './directory'
import type { Game } from './espn'

/* Team colors run from black to pale gold, so each one needs text that reads on it, and a version that shows up on a dark page. */

const rgb = (hex: string) => [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16))

function luminance(c: number[]) {
  const [r, g, b] = c.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

const css = (c: number[]) => `rgb(${c.map(Math.round).join(' ')})`
/** White or near-black, whichever reads better, leaning white as uniforms do. */
const ink = (c: number[]) => (luminance(c) > 0.2 ? '#111' : '#fff')

/** Lightens a color a step at a time until it stands out from a near-black page. */
function lift(c: number[]) {
  while (luminance(c) < 0.045) c = c.map((v) => v + (255 - v) * 0.06)
  return c
}

function shades(id: string, color?: string) {
  const hex = color ?? teamsById.get(id)?.color ?? ''
  const base = rgb(/^[0-9a-f]{6}$/i.test(hex) ? hex : '888888')
  return { base, dark: lift(base) }
}

/** Sets `--team` and `--team-ink` from a team's color. Goes with the `tinted` class, which picks the light or dark version. */
export function teamTint(id: string, color?: string): CSSProperties {
  const { base, dark } = shades(id, color)
  return { '--team-l': css(base), '--team-l-ink': ink(base), '--team-d': css(dark), '--team-d-ink': ink(dark) } as CSSProperties
}

/** A team's color and the text color that reads on it, for drawing a picture. */
export function teamColors(id: string, dark: boolean) {
  const color = shades(id)[dark ? 'dark' : 'base']
  return { fill: css(color), ink: ink(color) }
}

/** Sets `--away` and `--home` for a chart of two teams. Goes with the `matchup` class. */
export function matchupTint({ away, home }: Pick<Game, 'away' | 'home'>): CSSProperties {
  const a = shades(away.id, away.color)
  const h = shades(home.id, home.color)
  return { '--away-l': css(a.base), '--away-d': css(a.dark), '--home-l': css(h.base), '--home-d': css(h.dark) } as CSSProperties
}
