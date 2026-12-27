// A global panel occupies the main column in place of the conversation.
// ML Bench owns both the tree and the canvas. No data crosses a chat bridge.
window.__ModuleLoader__.load({
  id: '@local/ml-bench-lab',
  factory(require) {
    const h = require('react').createElement
    const panel = 'ml-bench-lab'

    function Icon({ size = 18 }) {
      return h('svg', {
        width: size, height: size, viewBox: '0 0 24 24', fill: 'none',
        stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round',
        strokeLinejoin: 'round', 'aria-hidden': true,
      },
      h('rect', { x: 3, y: 3, width: 6, height: 6, rx: 1.5 }),
      h('rect', { x: 15, y: 3, width: 6, height: 6, rx: 1.5 }),
      h('rect', { x: 15, y: 15, width: 6, height: 6, rx: 1.5 }),
      h('path', { d: 'M9 6h6M6 9v6a3 3 0 0 0 3 3h6' }))
    }

    function Lab() {
      return h('iframe', {
        title: 'ML Bench', src: 'http://127.0.0.1:8772/lab',
        referrerPolicy: 'no-referrer',
        sandbox: 'allow-scripts allow-same-origin allow-downloads allow-forms allow-modals',
        style: { border: 0, width: '100%', height: '100%', flex: 1, minHeight: 0 },
      })
    }

    return {
      inject: ['slots'],
      apply(ctx) {
        // Never embed a visitor's loopback server in a remote Harness site.
        if (location.origin !== 'http://127.0.0.1:3080') return
        ctx.effect(() => ctx.slots.inject('main', () =>
          ctx.slots.register({ name: 'main', key: panel }, Lab)), 'ML Bench main')
        ctx.effect(() => ctx.slots.inject('sidebar.panellist', () =>
          ctx.slots.register({
            name: 'sidebar.panellist', id: panel, label: 'ML Bench', order: 5,
          }, Icon)), 'ML Bench navigation')
      },
    }
  },
})
