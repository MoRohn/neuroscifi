import json
from playwright.sync_api import sync_playwright
B="https://morohn.github.io/neuroscifi/"; out=[]
with sync_playwright() as pw:
    import os
    for name in os.environ["BROWSERS"].split(","):
        b=getattr(pw,name).launch()
        for key,url in (("index",B),("get",B+"get/")):
            for w,scheme in ((390,"dark"),(1280,"light")):
                c=b.new_context(viewport={"width":w,"height":900},color_scheme=scheme); p=c.new_page(); errs=[]
                p.on("pageerror",lambda e: errs.append(str(e)[:160])); p.on("console",lambda m: errs.append(m.text[:160]) if m.type=="error" else None)
                p.goto(url,wait_until="load"); p.wait_for_timeout(3000)
                p.mouse.wheel(0,2500); p.wait_for_timeout(2500)
                sw=p.evaluate("()=>[document.documentElement.scrollWidth,document.documentElement.clientWidth]")
                svgs=p.evaluate("()=>document.querySelectorAll('svg path').length")
                p.screenshot(path=f"/out/{name}-{key}-{w}-{scheme}.png")
                out.append({"browser":name,"version":b.version,"page":key,"width":w,"scheme":scheme,"scroll":sw,"svg_paths":svgs,"errors":errs[:5]})
                c.close()
        b.close()
print(json.dumps(out))
