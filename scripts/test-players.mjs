import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/lib/players.ts', import.meta.url), 'utf8').replace(
  /^import \{ teamsById \}.*$/m,
  "const teamsById = new Map([['1', { full: 'Michigan State Spartans' }]])",
)
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText
const { parsePlayers, better, findPlayers } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`)

const columns = ['pid', 'name', 'team', 'gp', 'minPct', 'bpm', 'usg', 'to', 'tpm', 'tpa', 'efg', 'ts', 'twoa', 'fta']
const feed = parsePlayers({
  season: 2027,
  updatedAt: '2026-12-22T12:00:00Z',
  columns,
  players: [
    ['1', 'José Ábrego', '1', 10, 60, 5.04, 30, 10, 20, 50, 55, 60, 50, 30],
    ["2", "D'Andre Smith", '2', 10, 60, 5.01, 20, 15, 5, 8, 70, 75, 4, 10],
    ['3', 'Bench Guy', '2', 10, 5, 9, 25, 5, 1, 1, 50, 50, 1, 0],
    ['4', 'Star Smith', '2', 10, 80, 9, 25, 12, 30, 60, 50, 65, 60, 40],
  ],
})
const [jose, dre, bench, star] = feed.players
assert.equal(better(feed, jose, star, 'bpm'), star)
assert.equal(better(feed, star, jose, 'bpm'), star, 'Order must not matter')
assert.equal(better(feed, jose, dre, 'to'), jose, 'Fewer turnovers win')
assert.equal(better(feed, jose, dre, 'bpm'), null, 'Numbers that look equal have no winner')
assert.equal(better(feed, jose, dre, 'usg'), null, 'Usage has no winner')
assert.equal(better(feed, jose, bench, 'bpm'), null, 'Too few minutes to win')
assert.equal(better(feed, jose, dre, 'three'), null, 'Too few attempts to win')
assert.equal(better(feed, jose, star, 'three'), star)
assert.equal(feed.percentile(dre, 'efg'), null, '12 shots in 10 games is too few to rank')
assert.notEqual(feed.percentile(dre, 'ts'), null, 'Free throws count toward true shooting attempts')
assert.notEqual(feed.percentile(jose, 'efg'), null)
assert.equal(better(feed, jose, star, 'blk'), null, 'Missing numbers have no winner')
assert.deepEqual(findPlayers(feed.players, 'jose michigan'), [jose], 'Finds by name and team without accents')
assert.deepEqual(findPlayers(feed.players, 'dandre'), [dre])
assert.deepEqual(findPlayers(feed.players, "'"), [])
console.log('Player comparison and search validation passed.')
