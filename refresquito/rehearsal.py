#!/usr/bin/env python3
"""Runs Activepieces with podman and checks it the way the chart uses it.
  rehearsal.py up <image> [--root]   PostgreSQL + Redis + the image in a pod (port 18080); --root: as upstream's image runs
  rehearsal.py seed                  first user, a webhook flow (code step with an npm package + HTTP piece), one run
  rehearsal.py check                 the flow of `seed` still runs, and a new one too
  rehearsal.py git                   Git Sync: pushes the flows over ssh to a server in the pod (image SSHD, default ap-sshd)
  rehearsal.py stop                  stops the pod; the volumes aprh-* stay
"""
import json, os, subprocess, sys, time, urllib.request, urllib.error
B = 'http://127.0.0.1:18080'; STATE = os.path.expanduser('~/.cache/ap-rehearsal.json'); H = 'harbor.iaas.refresquito.io/common/'
ENV = {'AP_FRONTEND_URL': B, 'AP_ENVIRONMENT': 'prod', 'AP_EXECUTION_MODE': 'UNSANDBOXED', 'AP_TELEMETRY_ENABLED': 'false',
       'AP_DB_TYPE': 'POSTGRES', 'AP_POSTGRES_HOST': '127.0.0.1', 'AP_POSTGRES_PORT': '5432', 'AP_POSTGRES_DATABASE': 'activepieces',
       'AP_POSTGRES_USERNAME': 'activepieces', 'AP_POSTGRES_PASSWORD': 'rehearsal', 'AP_QUEUE_MODE': 'REDIS', 'AP_REDIS_HOST': '127.0.0.1',
       'AP_REDIS_PORT': '6379', 'AP_ENCRYPTION_KEY': '0123456789abcdef0123456789abcdef', 'AP_JWT_SECRET': 'rehearsal' * 7, 'AP_PORT': '8080'}

def pod(*a, check=True):
    r = subprocess.run(['podman', *a], capture_output=True, text=True)
    if check and r.returncode: sys.exit(f'podman {a[0]}: {r.stderr[-600:]}')
    return r.stdout.strip()

def call(path, body=None, token=None, method=None, timeout=60):
    q = urllib.request.Request(B + path, json.dumps(body).encode() if body is not None else None, method=method,
                               headers={'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(q, timeout=timeout) as r: t = r.read().decode(); s = r.status
    except urllib.error.HTTPError as e: t = e.read().decode(); s = e.code
    except OSError as e: return 0, str(e)
    try: return s, json.loads(t)
    except ValueError: return s, t

def must(what, r):
    if not 200 <= r[0] < 300: sys.exit(f'FAIL {what}: {r[0]} {str(r[1])[:700]}')
    return r[1]

def up(image, root):
    pod('pod', 'create', '--replace', '--name', 'aprh', '-p', '127.0.0.1:18080:8080', '--memory', '6g')
    pod('run', '-d', '--pod', 'aprh', '--name', 'aprh-pg', '-e', 'POSTGRES_USER=activepieces', '-e', 'POSTGRES_PASSWORD=rehearsal', '-e',
        'POSTGRES_DB=activepieces', '-e', 'PGDATA=/data/pgdata', '-v', 'aprh-pg:/data:U', H + 'pgvector:pg16-debian13')
    pod('run', '-d', '--pod', 'aprh', '--name', 'aprh-redis', H + 'redis:8.8-alpine3.24', 'redis-server', '--protected-mode', 'no')
    hard = [] if root else ['--read-only', '--read-only-tmpfs=false', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--tmpfs', '/tmp:mode=1777',
        '-v', 'aprh-home:/home/node/.activepieces:U', '-v', 'aprh-cache:/usr/src/app/cache:U', '-v', 'aprh-tmp:/usr/src/app/tmp:U']
    pod('run', '-d', '--pod', 'aprh', '--name', 'aprh-app', *hard, *sum((['-e', f'{k}={v}'] for k, v in ENV.items()), []), image)
    t = time.time()
    while time.time() - t < 100:
        if call('/api/v1/flags')[0] == 200: print(f'ok   API up in {time.time() - t:.0f} s'); return
        time.sleep(2)
    print(pod('logs', '--tail', '40', 'aprh-app', check=False)); sys.exit('FAIL the API does not answer')

def flow(token, project, name):
    pieces = {p['name']: p['version'] for p in must('pieces', call('/api/v1/pieces?limit=2000', token=token))}
    opts = {'errorHandlingOptions': {'retryOnFailure': {'value': False}, 'continueOnFailure': {'value': False}}}
    f = must('create flow', call('/api/v1/flows', {'displayName': name, 'projectId': project}, token))
    op = lambda type_, request: must(type_, call('/api/v1/flows/' + f['id'], {'type': type_, 'request': request}, token))
    respond = {'name': 'step_3', 'skip': False, 'type': 'PIECE', 'valid': True, 'displayName': 'Respond', 'settings': {
        'pieceName': '@activepieces/piece-webhook', 'pieceVersion': pieces['@activepieces/piece-webhook'], 'actionName': 'return_response',
        'input': {'responseType': 'json', 'respond': 'stop', 'fields': {'status': 200, 'headers': {}, 'body': {
            'code': '{{step_1}}', 'http': '{{step_2.status}}'}}}, 'propertySettings': {}, **opts}}
    http = {'name': 'step_2', 'skip': False, 'type': 'PIECE', 'valid': True, 'displayName': 'HTTP', 'settings': {
        'pieceName': '@activepieces/piece-http', 'pieceVersion': pieces['@activepieces/piece-http'], 'actionName': 'send_request',
        'input': {'method': 'GET', 'url': 'https://registry.npmjs.org/is-number/latest', 'headers': {}, 'queryParams': {}, 'authType': 'NONE',
                  'authFields': {}, 'body_type': 'none', 'body': {}, 'response_is_binary': False, 'use_proxy': False, 'failureMode': 'all'},
        'propertySettings': {}, **opts}, 'nextAction': respond}
    code = {'name': 'step_1', 'skip': False, 'type': 'CODE', 'valid': True, 'displayName': 'Code', 'settings': {
        'input': {'n': '{{trigger.body.n}}'}, 'sampleData': {}, 'sourceCode': {
            'code': "import isNumber from 'is-number';\nexport const code = async (i) => ({ twice: Number(i.n) * 2, ok: isNumber(i.n), uid: process.getuid() });",
            'packageJson': '{"dependencies":{"is-number":"7.0.0"}}'}, **opts}, 'nextAction': http}
    op('IMPORT_FLOW', {'displayName': name, 'schemaVersion': '17', 'notes': [], 'trigger': {'name': 'trigger', 'valid': True,
        'displayName': 'Webhook', 'type': 'PIECE_TRIGGER', 'settings': {'pieceName': '@activepieces/piece-webhook',
        'pieceVersion': pieces['@activepieces/piece-webhook'], 'triggerName': 'catch_webhook', 'input': {'authType': 'none', 'authFields': {}},
        'propertySettings': {}, 'sampleData': {}}, 'nextAction': code}})
    op('LOCK_AND_PUBLISH', {})
    op('CHANGE_STATUS', {'status': 'ENABLED'})
    for _ in range(40):
        if must('flow', call('/api/v1/flows/' + f['id'], token=token))['status'] == 'ENABLED': return f['id']
        time.sleep(1)
    sys.exit('FAIL the flow is not ENABLED')

def project(token):
    got = must('projects', call('/api/v1/projects?limit=10', token=token))['data']
    return (got[0] if got else must('create project', call('/api/v1/projects', {'displayName': 'Rehearsal'}, token)))['id']

def run(token, project, fid, n):
    t = time.time(); s, r = call(f'/api/v1/webhooks/{fid}/sync', {'n': n}, timeout=100)
    if s != 200 or not isinstance(r, dict) or r.get('code', {}).get('twice') != n * 2 or str(r.get('http')) != '200':
        print('FAIL run:', s, str(r)[:600])
        print(str(call(f'/api/v1/flow-runs?flowId={fid}&projectId={project}&limit=1', token=token)[1])[:1500]); sys.exit(1)
    print(f'ok   run of {fid} in {time.time() - t:.1f} s: {r}')

def web():
    with urllib.request.urlopen(B + '/', timeout=20) as r: html = r.read().decode(); cache = r.headers['Cache-Control']
    asset = html.split('/assets/')[1].split('"')[0]
    with urllib.request.urlopen(B + '/assets/' + asset, timeout=20) as r: got = r.headers['Cache-Control']
    if 'no-cache' not in cache or 'immutable' not in got: sys.exit(f'FAIL Cache-Control: {cache} / {got}')
    print('ok   the web and its cache headers')

def git(token, pid):
    d = os.path.expanduser('~/.cache/ap-rehearsal-ssh'); os.makedirs(d, exist_ok=True); key = d + '/key'
    if not os.path.exists(key): subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', key], check=True)
    pub = open(key + '.pub').read().strip()
    pod('run', '-d', '--replace', '--pod', 'aprh', '--name', 'aprh-ssh', os.environ.get('SSHD', 'localhost/ap-sshd'), 'bash', '-c',
        f"mkdir -p ~git/.ssh && echo '{pub}' > ~git/.ssh/authorized_keys && git init -q --bare -b main ~git/flows.git && "
        "git clone -q ~git/flows.git /tmp/w && cd /tmp/w && git -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m first && "
        "git push -q origin HEAD:main && chown -R git:git ~git && chmod 700 ~git/.ssh && exec /usr/sbin/sshd -D -e -o UsePAM=no")
    time.sleep(4)
    r = must('git repo', call('/api/v1/git-repos', {'projectId': pid, 'remoteUrl': 'git@127.0.0.1:flows.git', 'branch': 'main', 'branchType': 'DEVELOPMENT',
        'sshPrivateKey': open(key).read(), 'slug': 'rehearsal'}, token))
    must('push', call(f"/api/v1/git-repos/{r['id']}/push", {'type': 'PUSH_EVERYTHING', 'commitMessage': 'rehearsal'}, token))
    out = pod('exec', '-u', 'git', 'aprh-ssh', 'git', '-C', '/home/git/flows.git', 'log', '--stat', '--format=%s', 'main')
    if 'rehearsal' not in out or '.json' not in out: sys.exit('FAIL nothing pushed: ' + out)
    print('ok   Git Sync pushed over ssh:', ' | '.join(out.split('\n')[:4]))

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'up': return up(sys.argv[2], '--root' in sys.argv)
    if cmd == 'stop': return print(pod('pod', 'stop', 'aprh'))
    user = {'email': 'rehearsal@example.com', 'password': 'Rehearsal-1234'}
    if cmd == 'seed':
        r = call('/api/v1/authentication/sign-up', {**user, 'firstName': 'A', 'lastName': 'B', 'trackEvents': False, 'newsLetter': False})
        s = r[1] if r[0] == 200 else must('sign-in', call('/api/v1/authentication/sign-in', user))
        if not s.get('projectId'): s = must('create platform', call('/api/v1/platforms', {'name': 'Rehearsal'}, s['token']))
        for _ in range(40):   # the catalogue of pieces comes from cloud.activepieces.com on the first start
            p = call('/api/v1/pieces?limit=2000', token=s['token'])[1]
            if isinstance(p, list) and {'@activepieces/piece-webhook', '@activepieces/piece-http'} <= {x['name'] for x in p}: break
            time.sleep(2)
        pid = project(s['token']); fid = flow(s['token'], pid, 'seed'); json.dump({'flow': fid}, open(STATE, 'w')); return run(s['token'], pid, fid, 21)
    if cmd == 'check':
        web(); s = must('sign-in', call('/api/v1/authentication/sign-in', user)); print('ok   sign-in with the old user'); pid = project(s['token'])
        run(s['token'], pid, json.load(open(STATE))['flow'], 4)
        return run(s['token'], pid, flow(s['token'], pid, 'new'), 5)
    if cmd == 'git':
        s = must('sign-in', call('/api/v1/authentication/sign-in', user)); return git(s['token'], project(s['token']))
    sys.exit(__doc__)
main()
