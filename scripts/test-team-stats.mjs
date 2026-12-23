import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/lib/teamStats.ts', import.meta.url), 'utf8')
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const { parseTeamStats, teamStat, rankTier, TEAM_STAT_GROUPS } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`)
const python = readFileSync(new URL('../ratings/team_stats.py', import.meta.url), 'utf8')

const feed = parseTeamStats({
  season: 2027, through: '2026-12-22', keys: ['efg', 'to', 'threeRate'], average: [50, 18, 40],
  teams: [[1, 9, 4.2, [60, 15, 45], [44, 20, 30]], [2, 9, 0, [50, 15, 35], [50, 16, 41]], [3, 8, -2, [45, 21, null], [55, 14, 41]]],
})
const [efg, to] = TEAM_STAT_GROUPS[0].stats
const threes = { key: 'threeRate', label: '' }
const rank = (id, stat, side) => teamStat(feed, id, stat, side)?.rank
assert.deepEqual([rank('1', efg, 'offense'), rank('1', efg, 'defense')], [1, 1], 'Good shooting, and holding opponents to bad shooting')
assert.deepEqual([rank('1', to, 'offense'), rank('2', to, 'offense'), rank('3', to, 'offense')], [1, 1, 3], 'Few turnovers is good, and ties share a rank')
assert.equal(rank('1', to, 'defense'), 1, 'Forcing turnovers is good')
assert.deepEqual([rank('1', threes, 'defense'), rank('2', threes, 'defense')], [3, 1], 'Style stats rank by the most on both sides')
assert.equal(teamStat(feed, '3', threes, 'offense'), null)
assert.equal(teamStat(feed, '1', threes, 'offense').of, 2, 'Teams without a value are not counted')
assert.equal(teamStat(feed, '9', efg, 'offense'), null)
// Of 101 teams, rank r is the (101 - r)th percentile.
assert.deepEqual([1, 15, 16, 40, 41, 61, 62, 86, 87, 101].map((r) => rankTier({ rank: r, of: 101 })),
  ['elite', 'elite', 'above', 'above', 'average', 'average', 'below', 'below', 'poor', 'poor'])
assert.deepEqual(Object.fromEntries(TEAM_STAT_GROUPS.flatMap((g) => g.stats).map((s) => [s.key, s.good])), {
  efg: 'high', to: 'low', orb: 'high', ftr: 'high',
  three: 'high', two: 'high', rim: 'high', mid: 'high', ft: 'high', blk: 'low', stl: 'low',
  fast: 'high', half: 'high', second: 'high', offTo: 'high',
  threeRate: undefined, rimRate: undefined, midRate: undefined, fastRate: undefined,
  pts3: undefined, pts2: undefined, ptsFt: undefined, ast: undefined,
}, 'Which way is good for an offense')
for (const { key } of TEAM_STAT_GROUPS.flatMap((g) => g.stats)) assert.ok(python.includes(`"${key}": (`), `${key} is published`)
assert.throws(() => parseTeamStats({}))
console.log('Team stat ranks and directions validation passed.')
