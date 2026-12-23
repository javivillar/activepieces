// Resolves every module that the built server code imports, from the file that imports it. Prints those that are missing
// and, with --root, the ones found only in the dependencies of the root package.json.
const fs = require('node:fs'), path = require('node:path'), { createRequire, isBuiltin } = require('node:module')
const app = '/usr/src/app', seen = new Map(), missing = new Map(), fromRoot = new Set()
const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.name === 'node_modules' ? [] : e.isDirectory() ? walk(path.join(dir, e.name)) : /\.js$/.test(e.name) ? [path.join(dir, e.name)] : [])
const packages = ['server/api', 'server/worker', 'server/utils', 'shared', 'pieces/framework', 'pieces/common',
    ...fs.readdirSync(`${app}/packages/pieces/community`).map((p) => 'pieces/community/' + p)]
for (const p of packages) {
    const dist = `${app}/packages/${p}/dist`
    if (!fs.existsSync(dist)) { console.log('no dist:', p); continue }
    for (const file of walk(dist)) {
        for (const [, name] of fs.readFileSync(file, 'utf8').matchAll(/(?:\brequire|\bimport)\(["'`]([^"'`$]+)["'`]\)/g)) {
            if (name.startsWith('.') || isBuiltin(name) || name === 'redis-memory-server') continue   // see runtime-packages.js
            const key = p + ' ' + name
            if (seen.has(key)) continue
            seen.set(key, 1)
            const parts = name.split('/'), pkg = name.startsWith('@') ? parts.slice(0, 2).join('/') : parts[0]
            const where = createRequire(file).resolve.paths(pkg).find((d) => fs.existsSync(path.join(d, pkg)))
            if (!where) missing.set(key, path.relative(app, file))
            else if (where === `${app}/node_modules`) fromRoot.add(`${pkg}  (${p})`)
        }
    }
}
console.log(`${seen.size} imports, ${missing.size} missing`)
for (const [k, f] of missing) console.log('missing:', k, 'in', f)
if (process.argv.includes('--root')) for (const r of [...fromRoot].sort()) console.log('root:', r)
process.exit(missing.size ? 1 : 0)
