import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/lib/players.ts', import.meta.url), 'utf8').replace(
  /^import \{ teamsById \}.*$/m,
  "const teamsById = new Map([['1', { full: 'Michigan State Spartans' }]])",
)
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const { parsePlayers, better, findPlayers, searchPlayers, readSearch, writeSearch, formatStat, DEFAULT_SEARCH } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`)

const columns = ['id', 'name', 'team', 'gp', 'minPct', 'bpm', 'usg', 'to', 'tpm', 'tpa', 'efg', 'ts', 'twoa', 'fta']
const feed = parsePlayers({
  season: 2027,
  through: '2026-12-21',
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

const pool = parsePlayers({
  season: 2027,
  through: '2026-12-21',
  columns: ['id', 'name', 'team', 'conf', 'year', 'height', 'role', 'gp', 'minPct', 'bpm', 'to', 'usg', 'tpm', 'tpa'],
  players: [
    ['1', 'Ann Guard', '1', 'acc', 'Fr', '6-3', 'Guard', 10, 80, 5, 10, 24.96, 20, 50],
    ['2', 'Bo Guard', '2', 'mac', 'Sr', '6-1', 'Guard', 10, 60, 2, 20, 30, 1, 1],
    ['3', 'Cy Center', '2', 'mac', 'Sr', '6-11', 'Center', 10, 60, 8, 15, 20, 0, 0],
    ['4', 'Di Bench', '1', 'acc', 'Fr', '', 'Guard', 10, 30, 1, 12, 25, 18, 40],
  ],
})
const ids = (change) => searchPlayers(pool, { ...DEFAULT_SEARCH, ...change }).map((p) => p.id).join('')
assert.equal(ids({}), '312', 'Best first, among players with half the minutes')
assert.equal(ids({ minutes: 25 }), '3124')
assert.equal(ids({ flip: true }), '213', 'Worst first')
assert.equal(ids({ sort: 'to' }), '132', 'Fewer turnovers come first')
assert.equal(ids({ sort: 'three' }), '123', 'Too few attempts to rank sorts last, however good')
assert.equal(ids({ minutes: 25, sort: 'three', flip: true }), '1423', 'Even with the worst first')
assert.equal(ids({ rules: [{ key: 'three', op: 'min', value: 30 }] }), '1', 'Too few attempts can not pass a limit')
assert.equal(ids({ rules: [{ key: 'usg', op: 'min', value: 25 }] }), '12', '24.96 is shown as 25.0, so it passes')
assert.equal(ids({ rules: [{ key: 'usg', op: 'min', value: 25 }, { key: 'to', op: 'max', value: 15 }] }), '1', 'Every limit applies')
assert.equal(ids({ rules: [{ key: 'height', op: 'min', value: 75 }] }), '31')
assert.equal(ids({ minutes: 25, rules: [{ key: 'height', op: 'min', value: 60 }] }), '312', 'No listed height can not pass')
assert.equal(ids({ role: 'Guard', year: 'Sr' }), '2')
assert.deepEqual([ids({ conf: 'power' }), ids({ conf: 'other' }), ids({ conf: 'mac' })], ['1', '32', '32'])
assert.equal(formatStat('height', 83), `6'11"`)

const search = { rules: [{ key: 'bpm', op: 'min', value: -2.5 }, { key: 'to', op: 'max', value: 15 }], role: 'Guard', year: 'Fr', conf: 'big-12', minutes: 70, query: "o'neal & co", sort: 'three', flip: true }
assert.deepEqual(readSearch(new URLSearchParams(writeSearch(search).toString())), search, 'Filters survive a trip through the address')
assert.equal(writeSearch(DEFAULT_SEARCH).toString(), '')
assert.deepEqual(readSearch(new URLSearchParams('min=toString_5&min=ts_&min=ts_x&max=ts&minutes=0&sort=nope')), DEFAULT_SEARCH, 'Bad addresses are ignored')
console.log('Player comparison, filtering and search validation passed.')
