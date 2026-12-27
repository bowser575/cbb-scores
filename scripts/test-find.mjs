import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'

const { outputFiles } = await build({ entryPoints: [fileURLToPath(new URL('../src/lib/find.ts', import.meta.url))], bundle: true, format: 'esm', write: false, define: { 'import.meta.env': '{}' } })
const { find, PAGES } = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}`)

const player = (id, name, team, minPct) => ({ id, name, team, minPct })
const duke = find('duke').teams[0].id
const players = [
  player('1', 'José Ábrego', duke, 30),
  player('2', 'Duke Miles', '333', 60),
  player('3', 'Frank Star', duke, 80),
]
const teamNames = (q) => find(q).teams.map((t) => t.name)

assert.equal(teamNames('duke')[0], 'Duke')
assert.equal(teamNames('unc')[0], 'North Carolina', 'An abbreviation finds its team first')
assert.equal(teamNames('texas a&m')[0], 'Texas A&M', 'Punctuation is ignored')
assert.equal(teamNames('kansas')[0], 'Kansas', 'The exact name beats longer ones')
assert.ok(!teamNames('kansas').includes('Arkansas'), 'Words match from their start')
assert.equal(teamNames('onzaga')[0], 'Gonzaga', 'Letters inside a word count when nothing starts that way')
assert.deepEqual(find('duke', players).players.map((p) => p.id), ['2', '3', '1'], 'A player named Duke comes before players at Duke, then by minutes')
assert.deepEqual(find('jose duke', players).players.map((p) => p.id), ['1'], 'Finds by name and team without accents')
assert.deepEqual(find('rank', players).players, [], 'Frank is not a match for rankings')
assert.ok(find('rank').pages.some((p) => p.title === 'AP Top 25'))
assert.ok(find('acc').pages.some((p) => p.title === 'ACC standings' && p.to === '/standings?conf=2'))
assert.deepEqual(find('  '), { teams: [], players: [], pages: [] })
assert.deepEqual(find('zzzz', players), { teams: [], players: [], pages: [] })
assert.equal(new Set(PAGES.map((p) => p.to)).size, PAGES.length, 'Pages double as option IDs, so addresses must differ')
console.log('Search validation passed.')
