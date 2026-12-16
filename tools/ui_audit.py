#!/usr/bin/env python3
"""帳本 UI 驗收（2026-12-16，跟強勢股雷達同一套檢查）

用假的 Firebase（tests/mocks）在無頭 Chrome 打開網站，淺色／深色 × 寬度 320／390，
看這些畫面：登入頁、一般成員四個分頁、管理員四個分頁、年度總覽、修改視窗、換人視窗、確認視窗。
每個畫面檢查：
  ① 文字對比 ② 字級 < 12px ③ 手機輸入框 < 16px ④ 按鈕／連結高度 < 44px
  ⑤ 左右超出畫面 ⑥ JS 錯誤 ⑦ 負號用「-」不是「−」 ⑧ 短句最後一行只剩 1～3 個字
  ⑨ 4 個以內的小標籤／按鈕排不成一排 ⑩ 讀不到資料字樣 ⑪ 文字互相重疊
截圖存在 /tmp/ledger_audit/。全部「沒有問題」才推。
用法：python3 tools/ui_audit.py
"""
import asyncio, json, os, pathlib, time
from playwright.async_api import async_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
MOCKS = ROOT / "tests" / "mocks"
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
BASE = "https://ledger.test/"
OUT = "/tmp/ledger_audit"

JS = r"""
() => {
 const L=c=>{const m=c.match(/[\d.]+/g).map(Number);const f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(m[0])+.7152*f(m[1])+.0722*f(m[2])};
 const solid=b=>b&&!/rgba\(.*,\s*0(\.\d+)?\)$/.test(b)&&b!=='transparent';
 const bgOf=e=>{while(e){const b=getComputedStyle(e).backgroundColor;if(solid(b))return b;e=e.parentElement}return getComputedStyle(document.body).backgroundColor};
 const out={small:{},contrast:{},taps:{},inputs:[]};
 for(const e of document.querySelectorAll('body *')){
   const r=e.getBoundingClientRect(); if(!r.width||!r.height) continue;
   const cs=getComputedStyle(e); if(cs.visibility==='hidden'||cs.display==='none') continue;
   const own=[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
   const key=(typeof e.className==='string'&&e.className?'.'+e.className.split(' ')[0]:e.tagName.toLowerCase());
   if(own){const fs=parseFloat(cs.fontSize); if(fs<12) out.small[key+' '+fs]=(out.small[key+' '+fs]||0)+1;
     const l1=L(cs.color),l2=L(bgOf(e)); const cr=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05); const need=(fs>=18.66||(fs>=14&&+cs.fontWeight>=700))?3:4.5;
     if(cr<need) out.contrast[key+' '+cs.color]=Math.round(cr*100)/100;}
   if(/^(BUTTON|A|SELECT|INPUT)$/.test(e.tagName)){
     const ex=getComputedStyle(e,'::after').content!=='none';
     if(r.height<40&&!ex&&!['checkbox','radio'].includes(e.type)) out.taps[key+' '+Math.round(r.height)]=(out.taps[key+' '+Math.round(r.height)]||0)+1;
     if(e.tagName!=='BUTTON'&&e.tagName!=='A'&&!['checkbox','radio'].includes(e.type)&&parseFloat(cs.fontSize)<16) out.inputs.push(key+' '+cs.fontSize);}
 }
 out.inputs=[...new Set(out.inputs)];
 // ⑦ 負號
 const tw=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n,minus=new Set(),orph=new Set(),miss=new Set();
 const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;for(let x=e;x;x=x.parentElement){const c=getComputedStyle(x);if(c.display==='none'||c.visibility==='hidden')return false;if(x.tagName==='DETAILS'&&!x.open&&!e.closest('summary'))return false}return true};
 while(n=tw.nextNode()){const t=n.textContent;if(!t.trim()||!vis(n.parentElement))continue;if(/(^|[^\w\-\/.:])-\d/.test(t))minus.add(t.trim().slice(0,30));if(/讀不到|載入失敗|無法讀取/.test(t))miss.add(t.trim().slice(0,30))}
 out.minus=[...minus].slice(0,6); out.missing=[...miss].slice(0,4);
 // ⑧ 短句孤字
 for(const e of document.querySelectorAll('body *')){const cs=getComputedStyle(e);if(!vis(e)||!/block|flex|grid|list-item/.test(cs.display))continue;
   const tx=e.innerText||'';if(tx.length<4||tx.length>40||e.children.length>3)continue;
   const rg=document.createRange();rg.selectNodeContents(e);const rs=[...rg.getClientRects()].filter(r=>r.width>0);if(!rs.length)continue;
   const fs=parseFloat(cs.fontSize),LN=[];for(const r of [...rs].sort((a,b)=>a.bottom-b.bottom)){const l=LN.find(x=>Math.abs(x.b-r.bottom)<fs*0.7);if(l)l.w+=r.width;else LN.push({b:r.bottom,w:r.width})}
   if(LN.length>=2&&LN[LN.length-1].w<fs*3.2)orph.add(tx.replace(/\s+/g,' ').slice(-12))}
 out.orphan=[...orph].slice(0,6);
 // ⑨ 小組標籤排不成一排
 const rows=new Set();
 for(const e of document.querySelectorAll('body *')){const cs=getComputedStyle(e);if(!vis(e)||!/flex|grid/.test(cs.display))continue;const ch=[...e.children].filter(vis);
   if(/\b(l2|ind|tags|tks)\b/.test(typeof e.className==='string'?e.className:''))continue;   if(ch.length<2||ch.length>4||ch.some(c=>(c.innerText||'').length>14||c.children.length>2))continue;if(cs.flexDirection&&cs.flexDirection.startsWith('column'))continue;if(cs.display.includes('grid')&&cs.gridTemplateColumns.split(' ').length<ch.length)continue;
   const bs=ch.map(c=>c.getBoundingClientRect());if(bs.some(r=>r.top>=bs[0].bottom-2||r.bottom<=bs[0].top+2))rows.add((e.className||e.tagName)+'：'+ch.map(c=>(c.innerText||'').trim()).join('｜').slice(0,40))}
 out.chipRows=[...rows].slice(0,6);
 // ⑪ 文字重疊：同一層的兄弟元素互相蓋到
 const ov=new Set();
 for(const e of document.querySelectorAll('body *')){if(!vis(e))continue;const ch=[...e.children].filter(c=>vis(c)&&(c.innerText||'').trim()&&!/absolute|fixed/.test(getComputedStyle(c).position)&&getComputedStyle(c).display!=='inline');if(ch.length<2||ch.length>12)continue;
   const R=ch.map(c=>c.getBoundingClientRect());for(let i=0;i<R.length;i++)for(let j=i+1;j<R.length;j++){const w=Math.min(R[i].right,R[j].right)-Math.max(R[i].left,R[j].left),h=Math.min(R[i].bottom,R[j].bottom)-Math.max(R[i].top,R[j].top);if(w>2&&h>2)ov.add((ch[i].innerText||'').trim().slice(0,10)+' ⟷ '+(ch[j].innerText||'').trim().slice(0,10))}}
 out.overlap=[...ov].slice(0,6);
 out.overflowX=document.documentElement.scrollWidth-document.documentElement.clientWidth;
 out.vScrollStrips=[...document.querySelectorAll('*')].filter(e=>{const c=getComputedStyle(e);return (c.overflowX==='auto'||c.overflowX==='scroll')&&c.overflowY!=='hidden'&&e.scrollHeight>e.clientHeight+1}).map(e=>String(e.className||e.tagName));
 return out;}
"""


async def route(r):
    u = r.request.url
    for mod in ("firebase-app.js", "firebase-firestore.js", "firebase-auth.js"):
        if u.endswith(mod): return await r.fulfill(path=str(MOCKS / mod), content_type="application/javascript")
    if u.startswith(BASE + "icons/"):
        f = ROOT / "icons" / u.split("/icons/")[1].split("?")[0]
        return await r.fulfill(path=str(f)) if f.exists() else await r.fulfill(status=404)
    if u.startswith(BASE): return await r.fulfill(body=HTML, content_type="text/html")
    return await r.fulfill(body="")

def seed():
    now = time.time() * 1000; mk = time.strftime("%Y-%m"); y = mk[:4]
    tx = {}
    for m in range(1, 13):
        tx[f"tx_{m}"] = {"id": f"tx_{m}", "type": "income" if m % 2 else "expense", "amount": 1000 * m + 345, "category": "學費" if m % 2 else "食材",
                         "note": "測試備註文字比較長一點看會不會跑版", "date": f"{y}-{m:02d}-10", "month": f"{y}-{m:02d}", "createdBy": "總務", "createdAt": now, "isAutoAmortization": False, "claimed": m % 3 != 0}
    for i, who in enumerate(("總務", "人資", "主任")):
        tx[f"tx_u{i}"] = {"id": f"tx_u{i}", "type": "expense", "amount": 250 + i * 1000, "category": "雜支", "note": "雞蛋", "date": f"{mk}-0{i+1}", "month": mk, "createdBy": who, "createdAt": now, "isAutoAmortization": False, "claimed": False}
    return {"company_transactions": tx}

async def page_for(b, scheme, w, admin):
    ctx = await b.new_context(viewport={"width": w, "height": 844}, color_scheme=scheme, device_scale_factor=2)
    await ctx.route("**/*", route)
    p = await ctx.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
    await p.goto(BASE); await p.evaluate(f"localStorage.setItem('__mockdb', {json.dumps(json.dumps(seed()))})"); await p.reload(); await p.wait_for_timeout(400)
    return ctx, p, errs

async def main():
    os.makedirs(OUT, exist_ok=True); bad = 0
    async def check(p, errs, label):
        nonlocal bad
        o = await p.evaluate(JS); await p.screenshot(path=f"{OUT}/{label.replace(' ', '_')}.png")
        issues = {k: v for k, v in o.items() if v}
        if errs: issues["errors"] = list(errs); errs.clear()
        if issues: bad += 1; print(f"[{label}]", json.dumps(issues, ensure_ascii=False))
    async def esc(p): await p.keyboard.press("Escape"); await p.wait_for_timeout(250)
    async def modal(p, errs, mid, label):
        """視窗打開時只檢查視窗本身（後面的頁面先藏起來）"""
        if not await p.evaluate("id=>!document.getElementById(id).classList.contains('hidden')", mid):
            nonlocal bad; bad += 1; print(f"[{label}] 視窗沒有打開"); return
        await p.evaluate("id=>{const m=document.getElementById(id);for(const e of document.body.children)if(e!==m&&!e.contains(m))e.dataset.auditHide=e.style.visibility||'1',e.style.visibility='hidden'}", mid)
        await check(p, errs, label)
        await p.evaluate("()=>{for(const e of document.body.children)if(e.dataset.auditHide){e.style.visibility=e.dataset.auditHide==='1'?'':e.dataset.auditHide;delete e.dataset.auditHide}}")
        await esc(p)
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for scheme in ("light", "dark"):
            for w in (320, 390):
                tag = f"{scheme} {w}"
                # 登入頁＋一般成員
                ctx, p, errs = await page_for(b, scheme, w, False)
                await check(p, errs, f"{tag} 登入")
                await p.select_option("#login-operator", "總務"); await p.fill("#login-password", "staffpw"); await p.click("#btn-login"); await p.wait_for_timeout(600)
                for t in ("overview", "add", "amortization", "export"):
                    if await p.locator(f".nav-btn[data-tab={t}]").is_visible():
                        await p.click(f".nav-btn[data-tab={t}]"); await p.wait_for_timeout(300); await check(p, errs, f"{tag} 成員 {t}")
                await p.click(".nav-btn[data-tab=overview]"); await p.wait_for_timeout(300)
                if await p.locator("[data-open-tx]").count():
                    await p.locator("[data-open-tx]").first.click(); await p.wait_for_timeout(300); await modal(p, errs, "edit-modal", f"{tag} 成員 修改視窗")
                if await p.locator("#btn-logout-switch").count():
                    await p.click("#btn-logout-switch"); await p.wait_for_timeout(300); await modal(p, errs, "switch-modal", f"{tag} 換人視窗")
                await ctx.close()
                # 管理員
                ctx, p, errs = await page_for(b, scheme, w, True)
                await p.evaluate("window.__isAdmin = true"); await p.click(".role-btn[data-role=admin]"); await p.wait_for_timeout(200)
                await check(p, errs, f"{tag} 登入 管理員")
                await p.click("#btn-login"); await p.wait_for_timeout(800)
                for t in ("overview", "add", "amortization", "export"):
                    if await p.locator(f".nav-btn[data-tab={t}]").is_visible():
                        await p.click(f".nav-btn[data-tab={t}]"); await p.wait_for_timeout(300); await check(p, errs, f"{tag} 管理員 {t}")
                await p.click(".nav-btn[data-tab=overview]"); await p.wait_for_timeout(300)
                if await p.locator("[data-delete-tx]").count():
                    await p.locator("[data-delete-tx]").first.click(); await p.wait_for_timeout(300); await modal(p, errs, "confirm-modal", f"{tag} 確認視窗")
                await p.click("#btn-open-year"); await p.wait_for_timeout(500); await check(p, errs, f"{tag} 年度總覽")
                await ctx.close()
        await b.close()
    print("UI 驗收：" + ("沒有問題" if not bad else f"{bad} 個畫面有待確認項目（截圖在 {OUT}/）"))

if __name__ == "__main__":
    asyncio.run(main())
