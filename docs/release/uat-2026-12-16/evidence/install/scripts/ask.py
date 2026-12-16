import sys, time, json, re
from playwright.sync_api import sync_playwright
url, out, tag = sys.argv[1], sys.argv[2], sys.argv[3]
questions = sys.argv[4:]
res = {'url_host': url.split('#')[0], 'steps': []}
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1280, 'height': 860})
    t0 = time.time()
    pg.goto(url)
    pg.wait_for_timeout(4000)
    pg.screenshot(path=f'{out}/{tag}-0-open.png')
    res['steps'].append({'t': round(time.time()-t0, 1), 'what': 'opened', 'title': pg.title(),
                         'text': pg.inner_text('body')[:1500]})
    box = None
    for sel in ['textarea[placeholder*="Ask"]', 'input[placeholder*="Ask"]', '[contenteditable][aria-label*="Ask"]', 'textarea', '[role=textbox]']:
        loc = pg.locator(sel)
        if loc.count() and loc.first.is_visible():
            box = loc.first; res['box'] = sel; break
    for i, q in enumerate(questions, 1):
        if box is None:
            res['steps'].append({'what': 'no ask box found'}); break
        before = pg.inner_text('body')
        tq = time.time()
        box.fill(q)
        box.press('Enter')
        last = ''; stable = 0
        for _ in range(90):
            pg.wait_for_timeout(2000)
            cur = pg.inner_text('body')
            if cur == last: stable += 1
            else: stable = 0
            last = cur
            if stable >= 5 and time.time() - tq > 15: break
        pg.screenshot(path=f'{out}/{tag}-{i}-answer.png', full_page=False)
        new = cur
        opened = ''
        try:
            btn = pg.get_by_role('button', name='Open').last
            if btn.count() == 0: btn = pg.get_by_role('link', name='Open').last
            btn.click(timeout=5000)
            pg.wait_for_timeout(4000)
            pg.screenshot(path=f'{out}/{tag}-{i}-opened.png', full_page=True)
            opened = pg.inner_text('body')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(1000)
            if pg.url.split('#')[0] != url.split('#')[0]:
                pg.go_back(); pg.wait_for_timeout(2000)
            box = pg.locator(res['box']).first
        except Exception as e:
            opened = f'open failed: {e}'
        res.setdefault('opened', []).append(opened[:6000])
        # the part of the page that changed
        res['steps'].append({'t': round(time.time()-t0, 1), 'what': f'asked: {q}', 'waited_s': round(time.time()-tq, 1),
                             'text_after': new[:4000]})
    b.close()
json.dump(res, open(f'{out}/{tag}.json', 'w'), indent=1)
print('ok', res.get('box'))
