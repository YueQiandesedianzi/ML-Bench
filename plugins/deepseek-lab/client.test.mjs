// Browser module contract, using only Node built-ins. No model or DSH required.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { runInNewContext } from 'node:vm'

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8')
const manifest = JSON.parse(read('package.json'))

function mount(origin) {
  const registrations = new Map()
  const dispose = []
  let entry
  const window = { __ModuleLoader__: { load(module) { entry = module } } }
  runInNewContext(read('client.js'), { window, location: { origin } })
  assert.equal(entry.id, manifest.name)
  const plugin = entry.factory(name => {
    assert.equal(name, 'react')
    return { createElement: (tag, props) => ({ tag, props }) }
  })
  // The host does not provide any conversation or credential services to this panel.
  assert.deepEqual([...plugin.inject], ['slots'])
  plugin.apply({
    effect(setup) { dispose.push(setup()) },
    slots: {
      inject(name, setup) { return setup() },
      register(options, render) {
        registrations.set(options.name, { options, render })
        return () => registrations.delete(options.name)
      },
    },
  })
  return { registrations, unmount: () => dispose.reverse().forEach(fn => fn()) }
}

test('bundle and Web entry agree on the package and the main panel', () => {
  assert.ok(read(manifest.dsh.bundle.patch).includes("name: '" + manifest.name + "'"))
  assert.equal(manifest.dsh.client.platform, 'web')
  assert.equal(manifest.exports['./client'], './client.js')
  const { registrations, unmount } = mount('http://127.0.0.1:3080')
  assert.deepEqual([...registrations.keys()], ['main', 'sidebar.panellist'])
  const { options, render } = registrations.get('main')
  assert.notEqual(options.key, 'conversation')
  assert.equal(registrations.get('sidebar.panellist').options.id, options.key)
  const { tag, props } = render()
  assert.equal(tag, 'iframe')
  assert.equal(props.src, 'http://127.0.0.1:8772/lab')
  assert.equal(props.referrerPolicy, 'no-referrer')
  assert.doesNotMatch(props.sandbox, /top-navigation|popups/)
  unmount()
  assert.equal(registrations.size, 0)
})

test('other origins cannot embed a local lab through the plugin', () => {
  for (const origin of ['https://example.org', 'http://127.0.0.1:3081', 'http://127.0.0.1.example.org:3080']) {
    assert.equal(mount(origin).registrations.size, 0)
  }
})
