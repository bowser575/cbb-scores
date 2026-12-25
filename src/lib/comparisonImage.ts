import { teamColors } from './colors'
import { teamsById } from './directory'
import { monthDay } from './format'
import { better, COMPARED, comparedLabel, formatStat, headshotURL, throughDate, type PlayerFeed, type PlayerStats } from './players'

/* Draws a comparison as a picture to send to someone. Sizes are in a 540-wide drawing, enlarged when it's saved. */

const WIDTH = 540
const SCALE = 2.5
const HALF = WIDTH / 2
const EDGE = 20
const ROW = 28
const HEADING = 34
const FOOT = 50
const PHOTO = { width: 234, height: 170 }

interface TextStyle {
  size: number
  weight?: number
  color: string
  align?: CanvasTextAlign
}

const font = (size: number, weight = 400) => `${weight} ${size}px ${getComputedStyle(document.body).fontFamily}`

/** The picture as a PNG, in the light or dark colors the site is showing. */
export async function comparisonImage(a: PlayerStats, b: PlayerStats, feed: PlayerFeed, dark: boolean): Promise<File> {
  const photos = await Promise.all([a, b].map(loadPhoto))
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')!
  const theme = getComputedStyle(document.documentElement)
  const color = (name: string) => theme.getPropertyValue(name).trim()

  const names = [a, b].map((p) => fitName(ctx, p.name, HALF - 28))
  const nameSize = Math.min(...names.map((n) => n.size))
  const lineHeight = nameSize * 1.08
  // Names end level with each other, so a short one stays next to its team.
  const nameBottom = 20 + Math.max(...names.map((n) => n.lines.length)) * lineHeight
  const head = nameBottom + 74 + PHOTO.height
  const stats = COMPARED.reduce((sum, g) => sum + HEADING + g.stats.length * ROW, 0)
  const height = Math.ceil(head + 4 + stats + 14 + FOOT)

  // Changing a canvas's size clears it, so nothing is drawn before this.
  canvas.width = WIDTH * SCALE
  canvas.height = height * SCALE
  ctx.scale(SCALE, SCALE)
  ctx.fillStyle = color('--bg')
  ctx.fillRect(0, 0, WIDTH, height)

  /** `y` is the middle of the capital letters, which browsers agree on more than their own "middle". */
  const text = (s: string, x: number, y: number, { size, weight, color, align = 'left' }: TextStyle) => {
    ctx.font = font(size, weight)
    ctx.fillStyle = color
    ctx.textAlign = align
    ctx.fillText(s, x, y + size * 0.36)
  }

  ;[a, b].forEach((p, side) => {
    const { fill, ink } = teamColors(p.team, dark)
    const left = side * HALF
    const middle = left + HALF / 2
    ctx.fillStyle = fill
    ctx.fillRect(left + side, 0, HALF - 1, head)
    const { lines } = names[side]
    lines.forEach((line, i) => text(line, middle, nameBottom - lineHeight * (lines.length - i - 0.5), { size: nameSize, weight: 800, color: ink, align: 'center' }))
    text(teamsById.get(p.team)?.name ?? '', middle, nameBottom + 17, { size: 17, weight: 650, color: ink, align: 'center' })
    text([p.year, p.height, p.role].filter(Boolean).join(' · '), middle, nameBottom + 39, { size: 14, color: ink, align: 'center' })
    text(`${p.gp} games · ${p.mpg.toFixed(1)} min`, middle, nameBottom + 58, { size: 14, color: ink, align: 'center' })

    const photo = photos[side]
    if (photo) {
      // Photos come in one shape, but a differently shaped one still keeps its proportions.
      const zoom = Math.min(PHOTO.width / photo.width, PHOTO.height / photo.height)
      ctx.drawImage(photo, middle - (photo.width * zoom) / 2, head - photo.height * zoom, photo.width * zoom, photo.height * zoom)
    } else {
      const y = head - PHOTO.height / 2
      ctx.globalAlpha = 0.14
      ctx.fillStyle = ink
      ctx.beginPath()
      ctx.arc(middle, y, 54, 0, Math.PI * 2)
      ctx.fill()
      ctx.globalAlpha = 1
      text(initials(p.name), middle, y, { size: 38, weight: 700, color: ink, align: 'center' })
    }
  })

  let y = head + 4
  for (const group of COMPARED) {
    text(group.name, HALF, y + 21, { size: 15, weight: 750, color: color('--label'), align: 'center' })
    y += HEADING
    for (const key of group.stats) {
      const middle = y + ROW / 2
      const lead = better(feed, a, b, key)
      text(comparedLabel(key), HALF, middle, { size: 14, color: color('--label-2'), align: 'center' })
      ;[a, b].forEach((p, side) => {
        const won = lead === p
        text(formatStat(key, p.values[key]), side ? WIDTH - EDGE : EDGE, middle, { size: 17, weight: won ? 750 : 500, color: color('--label'), align: side ? 'right' : 'left' })
        // Both bars grow outward from the stat's name.
        const length = 116
        const inner = side ? HALF + 64 : HALF - 64
        const bar = (width: number, fill: string, alpha = 1) => {
          ctx.globalAlpha = alpha
          ctx.fillStyle = fill
          ctx.beginPath()
          ctx.roundRect(side ? inner : inner - width, middle - 6.5, width, 13, side ? [0, 3, 3, 0] : [3, 0, 0, 3])
          ctx.fill()
          ctx.globalAlpha = 1
        }
        bar(length, color('--fill'))
        const share = (feed.percentile(p, key) ?? 0) / 100
        if (share) bar(length * share, won ? teamColors(p.team, dark).fill : color('--label-3'), won ? 1 : 0.6)
      })
      y += ROW
    }
  }

  const foot = height - FOOT
  ctx.fillStyle = color('--sep')
  ctx.fillRect(EDGE, foot, WIDTH - EDGE * 2, 1)
  text('cbbscores.app', EDGE, foot + 25, { size: 17, weight: 800, color: color('--label') })
  text(`Bars are D-I percentiles · Through ${monthDay(throughDate(feed))}`, WIDTH - EDGE, foot + 25, { size: 13, color: color('--label-2'), align: 'right' })

  const png = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/png'))
  if (!png) throw new Error('Could not save the picture')
  return new File([png], `${a.name} vs ${b.name}.png`, { type: 'image/png' })
}

/** The player's photo, or null when there isn't one or it's too slow to wait for. */
async function loadPhoto(p: PlayerStats): Promise<ImageBitmap | null> {
  try {
    const response = await fetch(headshotURL(p), { signal: AbortSignal.timeout(6000) })
    return response.ok ? await createImageBitmap(await response.blob()) : null
  } catch {
    return null
  }
}

/** A name on one line, or two of similar length, shrunk only if a word is still too wide. */
function fitName(ctx: CanvasRenderingContext2D, name: string, width: number): { lines: string[]; size: number } {
  let size = 27
  const measure = (s: string) => {
    ctx.font = font(size, 800)
    return ctx.measureText(s).width
  }
  const widest = (lines: string[]) => Math.max(...lines.map(measure))
  const words = name.split(' ')
  const splits = words.slice(1).map((_, i) => [words.slice(0, i + 1).join(' '), words.slice(i + 1).join(' ')])
  let lines = [name]
  if (measure(name) > width && splits.length) lines = splits.reduce((best, s) => (widest(s) < widest(best) ? s : best))
  while (size > 12 && widest(lines) > width) size--
  return { lines, size }
}

const initials = (name: string) =>
  name
    .split(' ')
    .slice(0, 2)
    .map((word) => word[0])
    .join('')
