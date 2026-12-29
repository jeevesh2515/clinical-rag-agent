// Writes the rendered landing page into dist/index.html so crawlers that don't run JavaScript can read it.
// The browser still mounts the app with createRoot, so visitors get the same page as before.
import { readFile, writeFile } from 'node:fs/promises'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'

const vite = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
try {
  const { default: LandingPage } = await vite.ssrLoadModule('/src/components/LandingPage.tsx')
  const { ThemeProvider } = await vite.ssrLoadModule('/src/context/ThemeContext.tsx')
  const html = await readFile('dist/index.html', 'utf8')
  const root = '<div id="root"></div>'
  if (!html.includes(root)) throw new Error('dist/index.html has no empty #root to fill')
  const noop = () => {}
  const landing = createElement(LandingPage, {
    onLogin: noop, onRegister: noop, currentUser: null, onGoToDashboard: noop, onShowProfile: noop,
  })
  const app = renderToString(createElement(ThemeProvider, null, landing))
  if (!app.includes('<h1')) throw new Error('prerendered page has no h1')
  await writeFile('dist/index.html', html.replace(root, () => `<div id="root">${app}</div>`))
} finally {
  await vite.close()
}
