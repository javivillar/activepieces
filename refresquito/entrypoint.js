// docker-entrypoint.sh of upstream, in Node: the API and the worker under PM2.
const fs = require('node:fs')
const crypto = require('node:crypto')

const env = process.env
env.AP_CONTAINER_TYPE ||= 'WORKER_AND_APP'
env.AP_PORT ||= '8080'
const type = env.AP_CONTAINER_TYPE
const instances = Math.max(1, parseInt(env.AP_PM2_INSTANCES || '1', 10) || 1)

if (!env.AP_WORKER_TOKEN && env.AP_JWT_SECRET) {
    env.AP_WORKER_TOKEN = require('./packages/server/api/node_modules/jsonwebtoken').sign({ id: crypto.randomUUID(), type: 'WORKER' }, env.AP_JWT_SECRET,
        { expiresIn: '100y', keyid: '1', algorithm: 'HS256', issuer: 'activepieces' })
}

const common = { node_args: '--enable-source-maps', cwd: __dirname }
const apps = []
if (type === 'APP' || type === 'WORKER_AND_APP') {
    apps.push({ ...common, name: 'activepieces-app', script: 'packages/server/api/dist/src/bootstrap.js',
        instances, exec_mode: instances > 1 ? 'cluster' : 'fork', env: { AP_CONTAINER_TYPE: 'APP' } })
}
if (type === 'WORKER' || type === 'WORKER_AND_APP') {
    apps.push({ ...common, name: 'activepieces-worker', script: 'packages/server/worker/dist/src/bootstrap.js',
        instances: 1, exec_mode: 'fork' })
}
const config = '/tmp/ecosystem.config.js'
fs.writeFileSync(config, `module.exports = ${JSON.stringify({ apps })}`)
console.log(`Starting Activepieces with PM2 (${type} mode, port ${env.AP_PORT}, uid ${process.getuid()})`)
const pm2 = '/opt/tools/lib/node_modules/pm2/bin/pm2-runtime'
process.argv = [process.argv[0], pm2, 'start', config]
require(pm2)
