import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/lib/torvik.ts', import.meta.url), 'utf8')
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText
const { liveHomeChance, pregameHomeChance, formatChance } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`)
const game = { away: { id: '41' }, home: { id: '2390' } }

const near = (actual, expected, message) => assert.ok(Math.abs(actual - expected) < 0.005, `${message}: ${actual}`)
near(liveHomeChance(0.64, 0, 2400), 0.64, 'Tip-off keeps the pregame chance')
assert.ok(liveHomeChance(0.64, 0, 1200) > 0.55 && liveHomeChance(0.64, 0, 1200) < 0.64, 'A tie at half shrinks the edge')
assert.ok(liveHomeChance(0.64, -10, 1200) < 0.2, 'Down 10 at half is a long shot')
assert.ok(liveHomeChance(0.5, 3, 30) > 0.85, 'Up 3 with 30 seconds left is a strong favorite')
assert.equal(liveHomeChance(0.1, 1, 0), 1, 'Leading at the buzzer wins')
assert.equal(liveHomeChance(0.9, 0, 0), 0.5, 'Tied at the buzzer is a coin flip for overtime')
assert.deepEqual(pregameHomeChance({ ...game, odds: { spread: -7 } }, 0.4), { chance: 0.4, source: 'model' }, 'Our chance comes before the line')
near(pregameHomeChance({ ...game, odds: { spread: 0 } }).chance, 0.5, 'A pick-em line is even')
assert.ok(pregameHomeChance({ ...game, odds: { spread: -7 } }).chance > 0.7, 'Home favorite by the line')
assert.equal(pregameHomeChance({ ...game, odds: null }), null)
assert.equal(formatChance(0.001), '<1%')
assert.equal(formatChance(0.999), '>99%')
assert.equal(formatChance(0.644), '64%')

// espn.ts imports its neighbours; the parts under test only need stand-ins.
const espnSource = readFileSync(new URL('../src/lib/espn.ts', import.meta.url), 'utf8').replace(/^import .*$/gm, '') +
  '\nconst teamsById = new Map(), parseDate = () => null'
const espn = await import(`data:text/javascript;base64,${Buffer.from(ts.transpileModule(espnSource, { compilerOptions: { module: ts.ModuleKind.ESNext } }).outputText).toString('base64')}`)
const now = Date.parse('2026-12-22T23:00:00Z')
const at = (state, minutes) => ({ state, date: new Date(now + minutes * 60_000) })
assert.equal(espn.refreshDelay([at('final', -200), at('live', -30), at('pre', 60)], now), 20_000, 'Live games refresh quickly')
assert.equal(espn.refreshDelay([at('final', -200), at('pre', 10), at('pre', 60)], now), 600_000, 'Waits for the next tip-off')
assert.equal(espn.refreshDelay([at('pre', 600)], now), 1_800_000, 'Checks at least every half hour')
assert.equal(espn.refreshDelay([at('pre', -5)], now), 60_000, 'A late tip-off is checked every minute')
assert.equal(espn.refreshDelay([at('final', -200), at('pre', -600)], now), null, 'Nothing left to change')
const unset = (hours) => ({ state: 'pre', timeValid: false, date: new Date(now - hours * 3_600_000) })
assert.equal(espn.refreshDelay([unset(12)], now), 1_800_000, 'A game without a start time is checked all day')
assert.equal(espn.refreshDelay([unset(31)], now), null, 'Until the day is over')

const status = (state, completed) => espn.gameState({ state, completed })
assert.deepEqual([status('pre', false), status('in', false), status('post', true), status('post', false)], ['pre', 'live', 'final', 'off'], 'A called-off game is not a final')
const play = (type, text) => ({ type: { text: type }, text, shootingPlay: true, pointsAttempted: 2, coordinate: { x: 25, y: 9 } })
globalThis.fetch = async () => ({ ok: true, json: async () => ({ plays: [
  play('JumpShot', 'Jalik Dunkley misses 14-foot jumper'), play('JumpShot', 'Trmale Tipler makes 17-foot jumper'),
  play('LayUpShot', 'A Player makes layup'), play('DunkShot', 'A Player makes dunk'), play('TipShot', 'A Player makes tip in'),
] }) })
assert.deepEqual((await espn.summary('1')).plays.map((p) => p.shot.close), [false, false, true, true, true], 'A name is not a shot type')
console.log('Win probability and refresh timing validation passed.')
