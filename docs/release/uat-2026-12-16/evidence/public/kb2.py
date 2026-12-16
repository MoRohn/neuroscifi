from playwright.sync_api import sync_playwright
import json
B="https://morohn.github.io/neuroscifi/"
out={}
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for key,url in (("index",B),("get",B+"get/")):
        p=b.new_page(viewport={"width":1280,"height":900}); p.goto(url,wait_until="load"); p.wait_for_timeout(800)
        bad=[]
        for i in range(60):
            p.keyboard.press("Tab"); p.wait_for_timeout(700)
            r=p.evaluate("""()=>{const e=document.activeElement;if(!e||e===document.body)return null;const r=e.getBoundingClientRect();
              const hdr=[...document.querySelectorAll('header,nav,[class*=sticky],[class*=bar]')].filter(h=>{const s=getComputedStyle(h);return s.position==='sticky'||s.position==='fixed'}).map(h=>h.getBoundingClientRect().bottom);
              const cover=Math.max(0,...hdr);
              return {t:(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,30),inview:r.bottom>0&&r.top<innerHeight,under_header:r.top<cover&&r.bottom<=cover+2&&r.top>=0}}""")
            if r and (not r["inview"] or r["under_header"]): bad.append(r)
        out[key]=bad[:10]
        p.close()
    # get figure: moving under reduced motion? pause control?
    c=b.new_context(viewport={"width":1280,"height":900},reduced_motion="reduce"); p=c.new_page(); p.goto(B+"get/",wait_until="load"); p.wait_for_timeout(2000)
    fig=p.locator("svg").first
    frames=[]
    for i in range(6):
        frames.append(p.evaluate("()=>{const s=[...document.querySelectorAll('svg path')].slice(0,40).map(x=>x.getAttribute('d')||'').join('|');return s.length+':'+s.slice(0,400)}")); p.wait_for_timeout(2000)
    out["get_reduce_frames_distinct"]=len(set(frames))
    out["get_pause_controls"]=p.evaluate("()=>[...document.querySelectorAll('button')].map(b=>(b.innerText||b.getAttribute('aria-label')||'').trim()).filter(Boolean)")
    b.close()
print(json.dumps(out))
