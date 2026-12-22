// Bundles everything into one offline file: NODE_PATH=<node_modules with three + esbuild> node build.mjs
import fs from 'fs'
import { createRequire } from 'module'
const { buildSync } = createRequire(import.meta.url)('esbuild')
const js = buildSync({ entryPoints: ['app.js'], bundle: true, minify: true, write: false, format: 'iife', loader: { '.png': 'dataurl', '.jpg': 'dataurl', '.bin': 'binary' }, charset: 'utf8', nodePaths: [process.env.NODE_PATH] }).outputFiles[0].text
const page = fs.readFileSync('template.html', 'utf8').replace('/*APP*/', () => js.replaceAll('</script', '<\\/script'))
for (const f of ['mockup.html', 'index.html']) fs.writeFileSync(f, page) // index.html is the hosted copy
