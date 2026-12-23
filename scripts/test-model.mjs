import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const source = readFileSync(new URL('../src/lib/model.ts', import.meta.url), 'utf8').replace('import.meta.env', '({})')
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const { parseModel, projectionFor, projectRecord, rankConferences, teamRating } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`)

const raw = {
  season: 2027, updatedAt: '2026-12-23T14:00:00+00:00', through: '2026-12-22', games: [],
  columns: ['id', 'rank', 'change', 'off', 'def', 'net', 'tempo', 'wins', 'losses', 'conf'],
  teams: [[1, 1, 0, 120, 95, 25, 70, 9, 1, 8], [2, 2, 0, 125, 105, 20, 66, 8, 2, 7], [3, 3, 0, 110, 95, 15, 72, 7, 3, 8]],
  projections: [[10, 1, 80.4, 70.2, 0.8], [11, 2, 75.1, 74.9, 0.51]],
}
const feed = parseModel(raw)
const game = (id, home, away, state = 'pre', homeWon = false) => ({ id, state, home: { id: home, winner: homeWon }, away: { id: away, winner: !homeWon } })

assert.deepEqual(projectionFor(game('10', '1', '3'), '1', feed), { chance: 0.8, score: 80, oppScore: 70 })
const road = projectionFor(game('10', '1', '3'), '3', feed)
assert.ok(Math.abs(road.chance - 0.2) < 1e-9 && road.score === 70 && road.oppScore === 80, 'The visitor gets the other side')
assert.deepEqual(projectionFor(game('10', '3', '1'), '1', feed), { chance: 0.8, score: 80, oppScore: 70 }, 'ESPN swapping a neutral-site home team must not swap the projection')
assert.equal(projectionFor(game('99', '1', '3'), '1', feed), null)
assert.equal(projectionFor(game('10', '1', '3'), '1'), null)

const { offRank, defRank, tempoRank } = teamRating(feed, '1')
assert.deepEqual([offRank, defRank, tempoRank], [2, 1, 2], 'Low defense is good, and ties share a rank')
assert.equal(teamRating(feed, '3').defRank, 1)
assert.equal(teamRating(feed, '4'), null)

assert.deepEqual(rankConferences(feed), [{ id: '8', teams: 2, net: 20 }, { id: '7', teams: 1, net: 20 }], 'Average net rating by conference')
assert.deepEqual(rankConferences(parseModel({ ...raw, columns: raw.columns.slice(0, -1) })), [], 'A file without conferences has none to choose')

const games = [game('1', '1', '2', 'final', true), game('2', '2', '1', 'final', true), game('10', '1', '3'), game('11', '2', '1'), game('99', '1', '7')]
assert.deepEqual(projectRecord(games, '1', feed), { wins: 1, losses: 1, left: 2, unknown: 1, projWins: 2, projLosses: 2 })
assert.deepEqual(projectRecord([...games, game('3', '1', '3', 'off')], '1', feed), projectRecord(games, '1', feed), 'A canceled game is not a loss')
assert.equal(parseModel({ ...raw, projections: undefined }).projections.size, 0, 'A file without projections still loads')
console.log('Model projections, ranks and record validation passed.')
