import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { build } from 'esbuild'

const src = fileURLToPath(new URL('../src/', import.meta.url))
const { outputFiles } = await build({ entryPoints: [`${src}components/tabs.tsx`], bundle: true, format: 'esm', jsx: 'automatic', write: false, define: { 'process.env.NODE_ENV': '"production"' } })
const { TABS, tabInfo } = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}`)

for (const id of [...TABS.map((t) => t.id), 'search']) assert.equal(tabInfo(id).id, id)
for (const id of ['/evil.com', '\\evil.com', '//evil.com', 'javascript:alert(1)', '', undefined]) assert.equal(tabInfo(id).id, 'scores', 'An unknown tab never reaches a link')

// An address can put anything in its tab, so only useTab() may read it.
const readsTab = (code) => /\{[^}]*\btab\b[^}]*\}\s*=\s*useParams\b/.test(code) || /useParams(<[^(]*>)?\(\)\s*[!?]?\.\s*tab\b/.test(code)
assert.ok(readsTab("const { id = '', tab: navTab = 'scores' } = useParams()") && readsTab('useParams().tab') && !readsTab("const { id = '' } = useParams()"))
for (const file of readdirSync(src, { recursive: true }).map((f) => f.replaceAll('\\', '/')))
  if (/\.tsx?$/.test(file) && file !== 'components/tabs.tsx') assert.ok(!readsTab(readFileSync(src + file, 'utf8')), `src/${file} should get its tab from useTab()`)
console.log('Link safety validation passed.')
