"""HEAD-check every pinned weight file (size from the redirect's headers) and every pinned image digest (registry manifest)."""
import json, sys, urllib.request, urllib.error, subprocess, ssl
cat = json.load(open(sys.argv[1]))
out = {'weights': [], 'images': []}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
op = urllib.request.build_opener(NoRedirect)
for key, m in cat['models'].items():
    if key not in ('qwen3-30b-a3b-instruct-2507-fp8','qwen3-embedding-0.6b','qwen3-reranker-0.6b','whisper-large-v3-turbo','kokoro-82m','holo-3.1-9b'):
        continue    # Linux standard install's folders (deploy/*.env); the Mac-only ones are not checked here
    for f in m['files']:
        url = f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{f['path']}"
        req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'uat-check'})
        st, size, etag = None, None, None
        try:
            r = op.open(req, timeout=30); st = r.status; h = r.headers
        except urllib.error.HTTPError as e:
            st = e.code; h = e.headers
        size = h.get('X-Linked-Size') or h.get('Content-Length')
        etag = (h.get('X-Linked-Etag') or h.get('ETag') or '').strip('"')
        ok = st in (200, 302, 307) and size is not None and int(size) == f['size']
        sha_ok = (etag == f.get('sha256')) if len(etag) == 64 else None
        out['weights'].append({'model': key, 'path': f['path'], 'status': st, 'size_ok': ok, 'lfs_sha_matches': sha_ok})
for img in sys.argv[2:]:
    p = subprocess.run(['docker', 'manifest', 'inspect', img], capture_output=True, text=True, timeout=120)
    arches = []
    if p.returncode == 0:
        try:
            d = json.loads(p.stdout); arches = [x['platform']['architecture'] for x in d.get('manifests', [])] or ['single']
        except Exception: arches = ['?']
    out['images'].append({'image': img, 'resolvable': p.returncode == 0, 'arches': arches, 'err': p.stderr.strip()[:200]})
json.dump(out, open('/tmp/claude-1000/uat/install/j3/pins.json', 'w'), indent=1)
w = out['weights']
print('weights files', len(w), 'size_ok', sum(x['size_ok'] for x in w), 'sha match', sum(x['lfs_sha_matches'] is True for x in w), 'sha n/a', sum(x['lfs_sha_matches'] is None for x in w))
for x in w:
    if not x['size_ok'] or x['lfs_sha_matches'] is False: print('  PROBLEM', x)
for i in out['images']: print(i)
