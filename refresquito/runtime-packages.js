// Leaves in the workspace only what the server runs, before the production install:
// - the root package.json lists the dependencies of everything (web included); the server takes just these from it
//   (check-imports.js --root prints them, and the image test fails if one is missing)
// - api declares as devDependencies four pieces that it imports while it runs
const fs = require('node:fs')
const FROM_ROOT = ['@aws-sdk/client-secrets-manager', 'tiny-lru', 'tslib', 'zod']
const NOT_RUN = ['packages/web', 'packages/cli', 'packages/tests-e2e', 'packages/ee/embed-sdk', 'packages/pieces/core/*', 'packages/pieces/custom/*']
// newer versions that are safe only here: the pieces left out need other majors. tar 6 is of sqlite3's installer
const RESOLUTIONS = { '@fastify/static': '10.1.1', '@fastify/busboy': '3.2.7', 'fast-xml-parser': '5.12.1', 'form-data': '4.0.7', nodemailer: '10.0.6', tar: '8.0.2', undici: '7.30.5' }
const edit = (file, change) => { const p = JSON.parse(fs.readFileSync(file)); change(p); fs.writeFileSync(file, JSON.stringify(p, null, 2) + '\n') }

edit('package.json', (p) => {
    p.dependencies = Object.fromEntries(FROM_ROOT.map((n) => [n, p.dependencies[n]]))
    if (Object.values(p.dependencies).some((v) => !v)) throw new Error('a package of FROM_ROOT is no longer in package.json')
    delete p.devDependencies
    Object.assign(p.resolutions, RESOLUTIONS)
    p.workspaces = p.workspaces.filter((w) => !NOT_RUN.includes(w))
})
edit('packages/server/api/package.json', (p) => {
    for (const [n, v] of Object.entries(p.devDependencies)) if (n.startsWith('@activepieces/piece-')) p.dependencies[n] = v
    delete p.dependencies['redis-memory-server']   // AP_REDIS_TYPE=MEMORY, for development: it compiles Redis
})
for (const dir of ['packages/web', 'packages/cli', 'packages/tests-e2e', 'packages/ee']) fs.rmSync(dir, { recursive: true, force: true })
