import assert from 'node:assert/strict'
import { runInNewContext } from 'node:vm'
import { build } from 'esbuild'

const { outputFiles } = await build({
  entryPoints: [new URL('../src/lib/analytics.ts', import.meta.url).pathname],
  bundle: true, format: 'iife', globalName: 'analytics', write: false,
  define: { 'import.meta.env': 'env' },
})

const website = '01234567-89ab-cdef-0123-456789abcdef'
const saved = new Map()
const visits = []
const scripts = []
function load(hostname = 'cbbscores.app', id = website, prod = true) {
  const context = {
    env: { PROD: prod, VITE_UMAMI_WEBSITE_ID: id },
    URL, location: { hostname }, navigator: { language: 'en' }, screen: { width: 390, height: 844 },
    localStorage: {
      getItem: (k) => saved.get(k), setItem: (k, v) => saved.set(k, v), removeItem: (k) => saved.delete(k),
    },
    document: {
      referrer: 'https://example.com/private?query=hidden',
      createElement: () => ({ dataset: {} }),
      head: { append: (script) => scripts.push(script) },
    },
    window: { umami: { track: (payload) => visits.push(payload) } },
  }
  runInNewContext(outputFiles[0].text, context)
  return context
}

const { analytics } = load()
const view = { url: '/scores', title: 'Scoreboard' }
for (const args of [['localhost'], ['cbbscores.app', ''], ['cbbscores.app', 'invalid'], ['cbbscores.app', website, false]]) {
  await load(...args).analytics.track(view)
}
const blocked = load()
blocked.localStorage = null
assert.equal(blocked.analytics.setExcluded(true), null)
await blocked.analytics.track(view)
const dnt = load()
dnt.navigator.doNotTrack = '1'
await dnt.analytics.track(view)
assert.equal(analytics.setExcluded(true), true)
assert.equal(saved.get('umami.disabled'), '1')
await load().analytics.track(view)
assert.equal(scripts.length, 0, 'An excluded browser never requests the tracker, even after reload')

assert.equal(analytics.setExcluded(false), false)
const pending = analytics.track(view)
assert.equal(scripts[0].dataset.autoTrack, 'false')
assert.equal(scripts[0].dataset.websiteId, website)
analytics.setExcluded(true)
scripts[0].onload()
await pending
assert.equal(visits.length, 0, 'Opting out also skips queued visits')
analytics.setExcluded(false)
await analytics.track(view)
await analytics.track({ url: '/compare', title: 'Compare Players' })
assert.equal(visits[0].referrer, 'https://example.com')
assert.equal(visits[1].referrer, '/scores')
assert.equal(scripts.length, 1)
assert.equal(analytics.pagePath('/players/team/153'), '/team/153')
assert.equal(analytics.pagePath('/scores/player/5107880'), '/player/5107880')
assert.equal(analytics.pagePath('/scores/game/123'), '/game/123')
assert.equal(analytics.pagePath('/rankings/compare'), '/compare')
for (const path of ['/exclude', '/analytics', '/players?query=private', '/scores/player/private', '/']) {
  assert.equal(analytics.pagePath(path), undefined)
}
console.log('Analytics validation passed.')
