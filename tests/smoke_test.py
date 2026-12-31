#!/usr/bin/env python3
"""
帳本冒煙測試：用假的 Firebase（tests/mocks）在無頭 Chrome 裡跑一遍主要功能。
改完 index.html 後跑一次，全部 PASS 才推上去。

安裝（一次就好）：
    pip install playwright
    python -m playwright install chromium
執行：
    python3 tests/smoke_test.py            # 全部通過 exit 0，有失敗 exit 1
    python3 tests/smoke_test.py --shots    # 另外把各頁截圖存到 tests/screenshots/

注意：這裡測的是畫面邏輯，不會連到真的 Firebase，所以「資料庫規則」要另外到 Firebase 控制台的規則模擬器測。
"""
import asyncio, json, pathlib, sys, time
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
MOCKS = ROOT / "tests" / "mocks"
SHOTS = "--shots" in sys.argv
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
BASE = "https://ledger.test/"
results = []

def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  → {detail}" if detail and not ok else ""))

async def route(r):
    u = r.request.url
    for mod in ("firebase-app.js", "firebase-firestore.js", "firebase-auth.js"):
        if u.endswith(mod):
            return await r.fulfill(path=str(MOCKS / mod), content_type="application/javascript")
    if u.startswith(BASE + "icons/"):
        f = ROOT / "icons" / u.split("/icons/")[1].split("?")[0]
        return await r.fulfill(path=str(f)) if f.exists() else await r.fulfill(status=404)
    if u.startswith(BASE):
        return await r.fulfill(body=HTML, content_type="text/html")
    return await r.fulfill(body="")   # 字型等外部資源一律略過

async def new_page(browser, db=None, init="", scheme="light"):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme)
    await ctx.route("**/*", route)
    if init: await ctx.add_init_script(init)
    page = await ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.goto(BASE)
    await page.evaluate(f"localStorage.setItem('__mockdb', {json.dumps(json.dumps(db or {}))})")
    await page.reload(); await page.wait_for_timeout(300)
    return ctx, page, errors

async def staff_login(page, name="總務"):
    await page.select_option("#login-operator", name)
    await page.fill("#login-password", "staffpw")
    await page.click("#btn-login"); await page.wait_for_timeout(500)

async def admin_login(page):
    await page.evaluate("window.__isAdmin = true")
    await page.click(".role-btn[data-role=admin]")
    await page.click("#btn-login"); await page.wait_for_timeout(700)

def mockdb(page): return page.evaluate("JSON.parse(localStorage.getItem('__mockdb'))")
async def last_toast(page): return await page.evaluate("[...document.querySelectorAll('#toast-container div')].map(t=>t.textContent).pop() || ''")

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()

        # ---------- 一般成員 ----------
        ctx, p, errs = await new_page(b)
        await p.fill("#login-password", "wrong"); await p.select_option("#login-operator", "總務"); await p.click("#btn-login"); await p.wait_for_timeout(200)
        check("密碼錯誤擋下", "錯誤" in await p.text_content("#login-error"))
        await staff_login(p)
        check("一般成員登入", await p.text_content("#header-operator-name") == "總務")

        await p.click(".nav-btn[data-tab=add]")
        await p.fill("#tx-amount", "500"); await p.fill("#tx-note", "雞蛋"); await p.check("#tx-unclaimed")
        await p.click("#btn-submit-tx"); await p.wait_for_timeout(400)
        d = await mockdb(p); tx = next(iter(d["company_transactions"].values()))
        check("新增支出", tx["amount"] == 500 and tx["createdBy"] == "總務" and tx["claimed"] is False, tx)
        check("未請款提醒出現", "1 筆" in await p.inner_text("#unclaimed-banner"))
        check("未請款依經手人統計", await p.locator("[data-unclaimed-person=總務]").count() == 1)

        await p.click(f"[data-open-tx={tx['id']}]"); await p.fill("#edit-amount", "650"); await p.click("#edit-save-btn"); await p.wait_for_timeout(400)
        d = await mockdb(p); tx = d["company_transactions"][tx["id"]]
        check("修改金額並留紀錄", tx["amount"] == 650 and tx["editHistory"][0]["changes"]["amount"]["from"] == 500, tx.get("editHistory"))

        await p.click(f"[data-claim-tx={tx['id']}]"); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(400)
        d = await mockdb(p); tx = d["company_transactions"][tx["id"]]
        check("請款（不可逆）", tx["claimed"] is True and await p.locator(f"[data-claim-tx={tx['id']}]").count() == 0)
        await p.click(f"[data-open-tx={tx['id']}]"); await p.wait_for_timeout(100)
        check("已請款一般成員不能改", "管理員" in await p.text_content("#edit-lock-note"))
        await p.keyboard.press("Escape")

        await p.click(f"[data-delete-tx={tx['id']}]"); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(400)
        d = await mockdb(p)
        check("刪除＝標記，資料還在", d["company_transactions"][tx["id"]].get("deleted") is True and await p.text_content("#transaction-count") == "0 筆")

        await p.evaluate("window.__hang = true")
        await p.click(".nav-btn[data-tab=add]"); await p.fill("#tx-amount", "10"); await p.click("#btn-submit-tx"); await p.wait_for_timeout(5600)
        check("離線存檔不卡住", "尚未連線" in await last_toast(p) and not await p.is_disabled("#btn-submit-tx"))
        await p.evaluate("window.__hang = false")

        await p.click("#btn-logout-switch"); await p.wait_for_timeout(100)
        await p.click("[data-switch-name=人資]"); await p.wait_for_timeout(300)
        check("換人不用密碼", await p.text_content("#header-operator-name") == "人資")
        check("一般成員看不到管理功能", await p.evaluate("document.getElementById('admin-config-card').classList.contains('hidden')"))
        check("沒有 JS 錯誤（一般成員）", not errs, errs)
        await ctx.close()

        # ---------- 管理員 ----------
        now = time.time() * 1000
        seed = {"company_transactions": {
            f"tx_{m}": {"id": f"tx_{m}", "type": "income" if m % 2 else "expense", "amount": 1000 * m, "category": "學費" if m % 2 else "食材",
                        "note": "", "date": f"2026-{m:02d}-10", "month": f"2026-{m:02d}", "createdBy": "總務", "createdAt": now, "isAutoAmortization": False}
            for m in range(1, 13)}}
        ctx, p, errs = await new_page(b, seed)
        await admin_login(p)
        check("管理員登入", not await p.evaluate("document.getElementById('header-admin-badge').classList.contains('hidden')"))
        d = await mockdb(p)
        check("自動建立設定檔", "config" in d.get("settings", {}))

        await p.click(".nav-btn[data-tab=add]")
        default_owner = await p.evaluate("[...document.querySelectorAll('#owner-pills [aria-checked=true]')].map(b=>b.textContent.trim())[0]")
        check("管理員記帳預設經手人", default_owner == d["settings"]["config"]["adminDefaultOwner"], default_owner)

        await p.click(".nav-btn[data-tab=export]"); await p.wait_for_timeout(200)
        await p.click("#cfg-edit-toggle"); await p.fill("[data-cfg-new=staffNames]", "會計"); await p.click("[data-cfg-add=staffNames]")
        await p.click("#cfg-save"); await p.wait_for_timeout(400)
        d = await mockdb(p)
        check("設定頁新增成員", "會計" in d["settings"]["config"]["staffNames"])

        await p.click(".nav-btn[data-tab=overview]"); await p.click("#btn-open-year"); await p.wait_for_timeout(500)
        inc = sum(1000 * m for m in range(1, 13) if m % 2); exp = sum(1000 * m for m in range(1, 13) if not m % 2)
        bal = await p.text_content("#year-balance")
        check("年度總覽合計", bal.replace("−", "-") == f"{'-' if inc - exp < 0 else ''}${abs(inc - exp):,}", bal)
        if SHOTS:
            out = ROOT / "tests" / "screenshots"; out.mkdir(exist_ok=True)
            await p.screenshot(path=str(out / "year.png"), full_page=True)
            for tab in ("overview", "add", "amortization", "export"):
                await p.click(f".nav-btn[data-tab={tab}]"); await p.wait_for_timeout(200)
                await p.screenshot(path=str(out / f"admin_{tab}.png"), full_page=True)
        # 預算
        await p.click(".nav-btn[data-tab=export]"); await p.wait_for_timeout(200)
        await p.fill("[data-cfg-budget=食材]", "1000"); await p.click("#cfg-save"); await p.wait_for_timeout(400)
        d = await mockdb(p)
        check("設定預算", d["settings"]["config"].get("budgets", {}).get("食材") == 1000)

        # 回到本月、滑動切換月份（2026 年資料在別的月份）
        await p.click(".nav-btn[data-tab=overview]"); await p.wait_for_timeout(200)
        await p.click("#btn-prev-month"); await p.wait_for_timeout(200)
        check("回到本月按鈕出現", await p.is_visible("#btn-this-month"))
        await p.click("#btn-this-month"); await p.wait_for_timeout(200)
        check("回到本月", await p.is_hidden("#btn-this-month"))

        # 結帳鎖定：鎖住本月後不能新增
        await p.click("#btn-lock-month"); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(400)
        check("結帳鎖定", await p.is_visible("#month-lock-tag"))
        await p.click(".nav-btn[data-tab=add]"); await p.fill("#tx-amount", "50"); await p.click("#btn-submit-tx"); await p.wait_for_timeout(300)
        check("鎖定月份不能新增", "已結帳" in await last_toast(p))
        await p.click(".nav-btn[data-tab=overview]"); await p.click("#btn-lock-month"); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(400)
        check("解除鎖定", await p.is_hidden("#month-lock-tag"))

        # 常用項目＋再記一筆
        await p.click(".nav-btn[data-tab=add]")
        today = await p.input_value("#tx-date")
        await p.fill("#tx-date", "2026-12-31")
        await p.click("#btn-date-next")
        check("下一天依照目前選的日期跨年", await p.input_value("#tx-date") == "2027-01-01")
        await p.click("#btn-date-next")
        check("再按下一天會接著往後一天", await p.input_value("#tx-date") == "2027-01-02")
        await p.fill("#tx-date", "2028-02-28")
        await p.click("#btn-date-next")
        check("下一天會保留閏年的 2 月 29 日", await p.input_value("#tx-date") == "2028-02-29")
        await p.click("#btn-date-today")
        check("今天跳回裝置日期", await p.input_value("#tx-date") == today)
        selected_date = today[:8] + "02"
        await p.fill("#tx-date", selected_date)
        await p.fill("#tx-amount", "240"); await p.fill("#tx-note", "雞蛋"); await p.check("#tx-unclaimed")
        await p.click("#btn-submit-again"); await p.wait_for_timeout(400)
        check("再記一筆留在記帳頁", await p.is_visible("#tx-amount") and await p.input_value("#tx-amount") == "")
        check("儲存再記一筆保留選好的日期", await p.input_value("#tx-date") == selected_date)
        check("再記一筆保留尚未請款勾選", await p.is_checked("#tx-unclaimed"))
        check("常用項目出現", await p.locator("[data-quick]").count() >= 1)
        await p.click("[data-quick]"); await p.wait_for_timeout(100)
        check("常用項目帶入（不帶金額）", await p.input_value("#tx-amount") == "" and await p.input_value("#tx-note") == "雞蛋"
              and await p.evaluate("document.activeElement.id") != "tx-amount")   # 使用者要求：不要自己跳鍵盤
        await p.fill("#tx-amount", "241"); await p.fill("#tx-note", "下一筆雞蛋")
        await p.click("#btn-submit-again"); await p.wait_for_timeout(400)
        rows = (await mockdb(p))["company_transactions"].values()
        check("沿用勾選後下一筆也存為未請款", any(t["note"] == "下一筆雞蛋" and t.get("claimed") is False for t in rows))
        await p.uncheck("#tx-unclaimed"); await p.fill("#tx-amount", "242")
        await p.click("#btn-submit-again"); await p.wait_for_timeout(400)
        rows = (await mockdb(p))["company_transactions"].values()
        check("取消勾選後再記一筆維持未勾選", not await p.is_checked("#tx-unclaimed") and
              any(t["amount"] == 242 and t.get("claimed") is True for t in rows))
        await p.check("#tx-unclaimed"); await p.fill("#tx-amount", "243")
        await p.click("#btn-submit-tx"); await p.locator("#tab-overview").wait_for(state="visible")
        await p.click(".nav-btn[data-tab=add]")
        check("單次儲存後重新進入記帳頁時重設勾選", not await p.is_checked("#tx-unclaimed"))

        # 月報
        await p.click(".nav-btn[data-tab=export]"); await p.evaluate("window.print = () => { window.__printed = true }")
        await p.click("#btn-print-report"); await p.wait_for_timeout(200)
        report = await p.inner_text("#print-report")
        check("產生月報", await p.evaluate("window.__printed === true") and "月報" in report and "未請款清單" in report)

        check("沒有 JS 錯誤（管理員）", not errs, errs)
        await ctx.close()

        # 新裝置的登入選單要看到剛新增的「會計」
        ctx, p, errs = await new_page(b, d)
        opts = await p.eval_on_selector_all("#login-operator option", "os => os.map(o => o.textContent)")
        check("登入選單跟著設定更新", "會計" in opts, opts)
        await ctx.close()

        # 管理員重開 App 時網路不穩，不能被登出
        ctx, p, errs = await new_page(b, {}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(800)
        check("管理員重開不被登出", not await p.evaluate("document.getElementById('app-shell').classList.contains('hidden')"))
        await ctx.close()

        # 金額欄算式、複製一筆、跨月份搜尋、年度圖
        ctx, p, errs = await new_page(b)
        await staff_login(p)
        await p.click(".nav-btn[data-tab=add]"); await p.wait_for_timeout(200)
        check("打開記一筆不會自己跳鍵盤", await p.evaluate("document.activeElement.id") != "tx-amount")
        await p.fill("#tx-amount", "120+80"); await p.click('[data-calc-key="*"]'); await p.keyboard.type("2")
        check("金額欄算式預覽", await p.text_content("#tx-amount-result") == "= $280")
        await p.fill("#tx-note", "三張收據"); await p.check("#tx-unclaimed"); await p.click("#btn-submit-tx"); await p.wait_for_timeout(400)
        d = await mockdb(p); tx = next(t for t in d["company_transactions"].values() if t.get("note") == "三張收據")
        check("算式存成結果", tx["amount"] == 280, tx["amount"])
        await p.click(".nav-btn[data-tab=add]"); await p.fill("#tx-amount", "12+"); await p.click("#btn-submit-tx"); await p.wait_for_timeout(200)
        check("算式不完整擋下", "看不懂" in await last_toast(p))
        await p.click(".nav-btn[data-tab=overview]"); await p.click(f"[data-open-tx={tx['id']}]"); await p.wait_for_timeout(150)
        await p.click("#edit-copy-btn"); await p.wait_for_timeout(200)
        check("複製一筆", await p.input_value("#tx-amount") == "280" and await p.input_value("#tx-note") == "三張收據")
        check("沒有 JS 錯誤（算式/複製）", not errs, errs)
        await ctx.close()

        # 收據辨識帶入日期、總額和備註，確認儲存才寫入
        import base64
        ctx, p, errs = await new_page(b)
        await staff_login(p)
        await p.click(".nav-btn[data-tab=add]")
        await p.route("https://cdn.jsdelivr.net/npm/jsqr@1.4.0/+esm",
                      lambda route: route.fulfill(content_type="application/javascript",
                                                 body="export default () => ({ data: window.__receiptQr });"))
        await p.route("https://cdn.jsdelivr.net/npm/tesseract.js@6.0.1/dist/tesseract.esm.min.js",
                      lambda route: route.fulfill(content_type="application/javascript", body="""
                          export default { createWorker: async () => {
                              window.__receiptWorkers = (window.__receiptWorkers || 0) + 1;
                              return {
                                  recognize: async () => {
                                      if (window.__receiptText === null) throw Error("OCR unavailable");
                                      return { data: { text: window.__receiptText } };
                                  },
                                  removeFile: async name => { window.__receiptFileRemoved = name; },
                                  terminate: async () => {}
                              };
                          } };
                      """))
        png = await p.evaluate("document.createElement('canvas').toDataURL('image/png').split(',')[1]")
        file = {"name": "receipt.png", "mimeType": "image/png", "buffer": base64.b64decode(png)}
        await p.fill("#tx-note", "自己選的備註")
        await p.check("#tx-unclaimed")
        await p.evaluate("window.__receiptText = '115年09-10月\\n民國115/10/8 10:25:38\\n小計 1000\\n稅額 234\\n總 計 NTS1,234'")
        await p.set_input_files("#receipt-file", file)
        await p.get_by_text("請核對日期、金額和備註，再按儲存。", exact=True).wait_for()
        check("收據帶入民國日期和總額", await p.input_value("#tx-date") == "2026-10-08" and
              await p.input_value("#tx-amount") == "1234")
        check("收據辨識保留備註與請款狀態，等待確認", await p.input_value("#tx-note") == "自己選的備註" and
              await p.is_checked("#tx-unclaimed") and not (await mockdb(p)).get("company_transactions"))
        await p.click(".nav-btn[data-tab=add]")
        check("重按記一筆不會改掉已辨識的日期", await p.input_value("#tx-date") == "2026-10-08")
        await p.evaluate("window.__receiptText = '2026/10/08 10:25\\n總計 1000\\n應付金額 2000'")
        await p.set_input_files("#receipt-file", file)
        await p.get_by_text("請核對。未辨識：金額。", exact=True).wait_for()
        check("新收據的金額不確定時清除上一張自動填入的金額", await p.input_value("#tx-amount") == "" and
              await p.input_value("#tx-note") == "自己選的備註")
        await p.fill("#tx-amount", "1234")
        await p.click("#btn-submit-again")
        await p.wait_for_function("document.querySelector('#tx-amount').value === ''")
        tx = next(iter((await mockdb(p))["company_transactions"].values()))
        check("收據核對後才存入備註，表單無收據時間欄", "receiptTime" not in tx and tx["note"] == "自己選的備註" and
              tx["amount"] == 1234 and tx["date"] == "2026-10-08" and await p.locator("#receipt-time").count() == 0 and not errs)
        check("收據儲存再記一筆沿用已確認日期", await p.input_value("#tx-date") == "2026-10-08")
        qr_header = "AB1234567811512311234000010000000156E0000000012345678"
        await p.evaluate("qr => window.__receiptQr = qr", qr_header + "X" * 24 + ":**********:2:2:1:雞蛋:1:88:牛奶:1:99")
        await p.evaluate("text => window.__receiptText = text", "LOPIA\n電子發票證明聯\n115年11-12月\n2026-12-31 17:21:10 格式25\n總計 9999")
        await p.evaluate("window.__receiptWorkers = 0; window.__receiptFileRemoved = ''")
        await p.set_input_files("#receipt-file", [file, {**file, "name": "second.png"}])
        await p.get_by_text("請核對日期、金額和備註，再按儲存。", exact=True).wait_for()
        await p.wait_for_function("window.__receiptFileRemoved === '/input'")
        check("發票先採 QR 日期及總額，備註帶入店名和品名", await p.input_value("#tx-date") == "2026-12-31" and
              await p.input_value("#tx-amount") == "5486" and await p.input_value("#tx-note") == "LOPIA｜雞蛋、牛奶")
        check("多選照片後可逐張核對", await p.inner_text("#receipt-batch") == "第 1／2 張")
        await p.evaluate("qr => window.__receiptQr = qr", qr_header.replace("1151231", "1151230").replace("0000156E", "00000094"))
        await p.evaluate("window.__receiptText = null")
        await p.click("#btn-submit-tx")
        await p.wait_for_function("document.querySelector('#btn-skip-receipt').disabled === false")
        check("儲存後接續不同日期的下一張，兩張共用辨識引擎", await p.inner_text("#receipt-batch") == "第 2／2 張" and
              await p.input_value("#tx-amount") == "148" and await p.input_value("#tx-date") == "2026-12-30" and
              await p.input_value("#tx-note") == "" and await p.evaluate("window.__receiptWorkers") == 1)
        await p.click("#btn-skip-receipt")
        check("略過清除本張草稿和照片批次", not await p.is_visible("#receipt-batch") and
              await p.input_value("#tx-amount") == "" and len((await mockdb(p))["company_transactions"]) == 2)
        await ctx.close()

        # 奶蛙心情：虧超過破產線＝破產、賺超過大賺線＝大賺、沒帳＝還沒記帳
        import time as _t
        M = _t.strftime("%Y-%m")
        def _tx(i, typ, amt): return {"id": f"tx_m{i}", "type": typ, "amount": amt, "category": "食材", "note": "", "date": f"{M}-03", "month": M, "createdBy": "總務", "createdAt": 1, "isAutoAmortization": False, "claimed": True}
        for want, txs in [("empty", []), ("broke", [_tx(1, "expense", 60000)]), ("danger", [_tx(1, "expense", 40000)]), ("rich", [_tx(1, "income", 120000)]), ("even", [_tx(1, "income", 10), _tx(2, "expense", 10)])]:
            ctx, p, errs = await new_page(b, {"company_transactions": {t["id"]: t for t in txs}})
            await staff_login(p)
            check(f"奶蛙：{want}", f"tier-{want}" in (await p.get_attribute("#mascot-wrap", "class")))
            await ctx.close()

        # 管理員批次請款：只結清選定經手人的當月帳，金額有變動時整批停下
        from datetime import date, timedelta
        prior_month = (date.fromisoformat(M + "-01") - timedelta(days=1)).strftime("%Y-%m")
        base = {**_tx(1, "expense", 300), "createdBy": "主任", "claimed": False}
        claim_rows = {
            "tx_bulk1": {"amount": 1638, "note": "消毒水"},
            "tx_bulk2": {"amount": 2000, "note": "獎金"},
            "tx_other": {"createdBy": "人資"},
            "tx_prior": {"month": prior_month, "date": prior_month + "-03"},
            "tx_paid": {"claimed": True, "claimedAt": 1},
            "tx_deleted": {"deleted": True},
            "tx_auto": {"isAutoAmortization": True},
            "tx_income": {"type": "income"},
        }
        claim_seed = {
            "company_transactions": {key: {**base, **changes, "id": key} for key, changes in claim_rows.items()},
            "settings": {"locks": {"months": [M], "log": []}},
        }
        ctx, p, errs = await new_page(b, claim_seed)
        await admin_login(p)
        check("未選經手人時沒有全部結清按鈕", not await p.is_visible("#btn-claim-all"))
        await p.click("[data-unclaimed-person=主任]")
        await p.fill("#search-input", "消毒水")
        check("搜尋時不顯示全部結清", not await p.is_visible("#btn-claim-all"))
        await p.fill("#search-input", "")
        await p.click("#btn-claim-all")
        message = await p.inner_text("#confirm-message")
        check("全部結清確認列出經手人、筆數和金額", "主任" in message and "2 筆" in message and "$3,638" in message, message)
        await p.click("#confirm-cancel-btn")
        check("取消全部結清不寫入", (await mockdb(p))["company_transactions"] == claim_seed["company_transactions"])

        await p.click("#btn-claim-all")
        await p.evaluate("""() => { const db = JSON.parse(localStorage.__mockdb); db.company_transactions.tx_bulk2.amount = 2100; localStorage.__mockdb = JSON.stringify(db); }""")
        await p.click("#confirm-ok-btn")
        await p.get_by_text("帳目有變動，請確認目前的未請款清單。", exact=True).wait_for()
        current = (await mockdb(p))["company_transactions"]
        check("有一筆金額變動時整批不標記", not current["tx_bulk1"]["claimed"] and not current["tx_bulk2"]["claimed"])

        await p.reload()
        await admin_login(p)
        await p.click("[data-unclaimed-person=主任]")
        await p.click("#btn-claim-all")
        await p.click("#confirm-ok-btn")
        await p.get_by_text("已結清 主任 的 2 筆請款", exact=True).wait_for()
        updated = (await mockdb(p))["company_transactions"]
        first, second = updated["tx_bulk1"], updated["tx_bulk2"]
        check("鎖定月份也能結清當月指定經手人的帳", first["claimed"] is True and second["claimed"] is True and
              first["claimedBy"] == second["claimedBy"] == "管理員" and first["claimedAt"] == second["claimedAt"] > 0)
        check("批次結清保留別人、別月及不符合的帳", all(
            updated[key] == claim_seed["company_transactions"][key] for key in claim_rows if key not in ("tx_bulk1", "tx_bulk2")))
        await p.locator("#btn-claim-all").wait_for(state="hidden")
        check("沒有 JS 錯誤（全部結清）", not errs, errs)
        await ctx.close()
        ctx, p, errs = await new_page(b, claim_seed)
        await staff_login(p)
        await p.click("[data-unclaimed-person=主任]")
        check("一般成員沒有全部結清按鈕", not await p.is_visible("#btn-claim-all"))
        await ctx.close()

        # 完整備份＋還原：只補回不見的，不改現有的
        bdb = {"company_transactions": {f"tx_b{i}": {**_tx(i, "expense", 100), "id": f"tx_b{i}", "claimedBy": "人資", "createdBy": "人資"} for i in range(3)}}
        ctx, p, errs = await new_page(b, bdb, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(800)
        check("沒備份時提醒管理員", await p.is_visible("#backup-banner"))
        async with p.expect_download() as dl: await p.click("#btn-backup-banner")
        bpath = "/tmp/_smoke_backup.json"; await (await dl.value).save_as(bpath)
        bk = json.load(open(bpath, encoding="utf-8"))
        check("下載完整備份", len(bk["data"]["company_transactions"]) == 3 and bk["app"] == "company-ledger")
        await p.click("#confirm-cancel-btn")
        check("取消下載不記錄備份", not (await mockdb(p))["settings"]["config"].get("lastBackupAt"))
        async with p.expect_download(): await p.click("#btn-backup-banner")
        await p.evaluate("window.__delayBackupDate = true")
        await p.click("#confirm-ok-btn")
        await p.locator("#toast-container").get_by_text("備份時間等待同步", exact=True).wait_for(timeout=8000)
        cached_date = "JSON.parse(localStorage.company_ledger_801d1_config).lastBackupAt"
        check("備份日期等待雲端確認時保留提醒和原日期", await p.is_visible("#backup-banner") and
              not await p.evaluate(cached_date) and "已記錄備份時間" not in await p.inner_text("#toast-container"))
        await p.click(".nav-btn[data-tab=export]")
        await p.fill("[data-cfg-budget=食材]", "2400")
        await p.click("#cfg-save")
        await p.evaluate("window.__settleBackupDate(true)")
        await p.get_by_text("已記錄備份時間", exact=True).wait_for()
        await p.wait_for_function(cached_date)
        confirmed_date = await p.evaluate(cached_date)
        bconfig = (await mockdb(p))["settings"]["config"]
        check("同步後更新備份日期，儲存其他設定保留新日期", bconfig["lastBackupAt"] == confirmed_date and
              bconfig["budgets"]["食材"] == 2400 and "今天" in await p.inner_text("#backup-last"))
        async with p.expect_download(): await p.click("#btn-backup")
        await p.click("#confirm-ok-btn")
        await p.evaluate("window.__settleBackupDate(false)")
        await p.get_by_text("備份時間未能記錄，請確認連線後再試", exact=True).wait_for()
        check("備份時間同步失敗時保留上次確認日期", await p.evaluate(cached_date) == confirmed_date)
        for defect in ("缺少編號", "筆數不符", "重複編號", "缺少攤提清單"):
            broken = json.loads(json.dumps(bk))
            rows = broken["data"]["company_transactions"]
            if defect == "缺少編號": del rows[0]["id"]
            if defect == "筆數不符": rows.pop()
            if defect == "重複編號": rows[0]["id"] = rows[1]["id"]
            if defect == "缺少攤提清單": del broken["data"]["company_amortizations"]
            await p.evaluate("document.querySelector('#toast-container').replaceChildren()")
            await p.set_input_files("#restore-file", dict(name="bad.json", mimeType="application/json", buffer=json.dumps(broken).encode()))
            await p.wait_for_timeout(150)
            check("拒絕還原：" + defect, "不完整" in await last_toast(p))
        await p.evaluate("()=>{const d=JSON.parse(localStorage.getItem('__mockdb'));delete d.company_transactions.tx_b0;d.company_transactions.tx_b1.note='改過';localStorage.setItem('__mockdb',JSON.stringify(d));}")
        await p.set_input_files("#restore-file", bpath); await p.wait_for_timeout(400)
        await p.click("#confirm-ok-btn"); await p.wait_for_timeout(600)
        d = (await mockdb(p))["company_transactions"]
        check("還原補回不見的帳", "tx_b0" in d and d["tx_b0"]["createdBy"] == "人資")
        check("還原不改現有的帳", d["tx_b1"]["note"] == "改過")
        check("沒有 JS 錯誤（備份）", not errs, errs)
        await ctx.close()

        # 設定頁防誤觸：沒按「增減名單」看不到刪除鈕；刪除要再確認；放棄修改要再確認
        ctx, p, errs = await new_page(b, {}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(800); await p.click(".nav-btn[data-tab=export]"); await p.wait_for_timeout(200)
        check("平常看不到刪除鈕", await p.locator("[data-cfg-del]").count() == 0 and not await p.is_visible("#cfg-reset"))
        await p.click("#cfg-edit-toggle")
        await p.click("[data-cfg-del=staffNames] >> nth=1"); await p.wait_for_timeout(100)
        check("刪除後出現放棄修改", await p.is_visible("#cfg-reset"))
        await p.click("#cfg-save"); await p.wait_for_timeout(150)
        msg = await p.text_content("#confirm-message")
        check("儲存前列出要刪的", "人資" in msg, msg)
        await p.click("#confirm-cancel-btn"); await p.click("#cfg-reset"); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(150)
        check("放棄修改恢復名單", "人資" in await p.inner_text("#cfg-editor") and await p.locator("[data-cfg-del]").count() == 0)
        check("備份還原收起來", not await p.is_visible("#btn-restore"))
        check("沒有 JS 錯誤（設定防誤觸）", not errs, errs)
        await ctx.close()

        # 固定攤提：填總金額＋月數自動算，零頭放第一期
        ctx, p, errs = await new_page(b, {}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(800); await p.click(".nav-btn[data-tab=amortization]")
        await p.fill("#amort-title", "冷氣"); await p.fill("#amort-total", "100000"); await p.click('[data-amort-n="12"]')
        check("攤提預覽", "第 1 期 $8,337" in await p.text_content("#amort-preview"))
        await p.click("#btn-submit-amort"); await p.wait_for_timeout(2500)
        r = list((await mockdb(p))["company_amortizations"].values())[0]
        check("攤提每月整數、零頭在第一期", r["amount"] == 8333 and r["firstAmount"] == 8337 and r["totalMonths"] == 12, r)
        autos = [t for t in (await mockdb(p)).get("company_transactions", {}).values() if t.get("isAutoAmortization")]
        check("第一期入帳金額", len(autos) == 1 and autos[0]["amount"] == 8337, autos)
        check("沒有 JS 錯誤（攤提）", not errs, errs)
        await ctx.close()

        # 收入攤提：每人金額 × 人數，每月記收入
        ctx, p, errs = await new_page(b, {}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(800); await p.click(".nav-btn[data-tab=amortization]")
        await p.click("[data-amort-dir=income]")
        await p.fill("#amort-title", "註冊費"); await p.fill("#amort-per", "18000"); await p.fill("#amort-people", "7"); await p.click('[data-amort-n="6"]')
        check("收入攤提預覽", "× 7 人 = $126,000" in await p.text_content("#amort-preview"))
        await p.fill("#amort-per", "10000")
        preview = await p.text_content("#amort-preview")
        check("收入按每人分攤零頭", "$11,690" in preview and "$11,662" in preview)
        await p.click("#btn-submit-amort"); await p.wait_for_timeout(2500)
        autos = [t for t in (await mockdb(p)).get("company_transactions", {}).values() if t.get("isAutoAmortization")]
        check("收入攤提入帳為收入", len(autos) == 1 and autos[0]["type"] == "income" and autos[0]["amount"] == 11690, autos)
        check("沒有 JS 錯誤（收入攤提）", not errs, errs)
        await ctx.close()

        # 註冊費人數異動：加入、離開退費、刪除異動都會自動補差額
        def _addm(k, n):
            y, m = map(int, k.split("-")); m += n; y += (m - 1) // 12; m = (m - 1) % 12 + 1; return f"{y}-{m:02d}"
        _S = _addm(M, -2)
        _rule = {"id": "rule_reg", "title": "註冊費", "type": "income", "amount": 21000, "firstAmount": 21000, "totalAmount": 126000, "perPerson": 18000, "headcount": 7, "totalMonths": 6, "startMonth": _S, "dayOfMonth": 5, "category": "學費", "active": True, "createdAt": 1}
        def _net(d, mk): return sum((1 if t["type"] == "income" else -1) * t["amount"] for t in d.get("company_transactions", {}).values() if (t.get("amortRuleId") == "rule_reg" or t.get("amortizationId") == "rule_reg") and t["month"] == mk)
        ctx, p, errs = await new_page(b, {"company_amortizations": {"rule_reg": _rule}}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(2500); await p.click(".nav-btn[data-tab=amortization]")
        d = await mockdb(p)
        check("人數攤提補記到本月", [_net(d, m) for m in [_S, _addm(_S, 1), M]] == [21000, 21000, 21000])
        async def _hc(kind, mk, k, refund=None):
            await p.click('[data-hc-open="rule_reg"]'); await p.click(f"[data-hc-kind={kind}]"); await p.fill("#hc-month", mk); await p.fill("#hc-count", str(k))
            if refund is not None: await p.fill("#hc-refund", str(refund))
            await p.click("#hc-save-btn"); await p.wait_for_timeout(2500)
        await _hc("join", _addm(_S, 1), 1)
        d = await mockdb(p)
        check("中途加入補差額", [_net(d, m) for m in [_S, _addm(_S, 1), M]] == [21000, 24000, 24000])
        await _hc("leave", M, 1, 20000)
        d = await mockdb(p)
        check("離開退太多記支出", _net(d, M) == 24000 + 9000 - 20000 and any(t["type"] == "expense" and t.get("amortRuleId") == "rule_reg" for t in d["company_transactions"].values()))
        await p.locator('[data-hc-del="rule_reg"]').first.click(); await p.click("#confirm-ok-btn"); await p.wait_for_timeout(2500)
        d = await mockdb(p)
        check("刪除異動自動調回", _net(d, _addm(_S, 1)) == 21000)
        check("沒有 JS 錯誤（人數異動）", not errs, errs)
        await ctx.close()

        # 結帳鎖定讀到之前不自動入帳；鎖定的月份不入帳
        ctx, p, errs = await new_page(b, {"company_amortizations": {"rule_reg": {**_rule, "startMonth": M}}, "settings": {"locks": {"months": [M], "log": []}}}, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_timeout(2500)
        check("鎖定月份不自動入帳", not (await mockdb(p)).get("company_transactions"))
        check("沒有 JS 錯誤（鎖定）", not errs, errs)
        await ctx.close()

        # 編輯攤提：用實際入帳金額重算，跳過鎖定月，已入帳明細不變
        next_month, first_open = _addm(M, 1), _addm(M, 2)
        split = {**_rule, "id": "rule_split", "title": "設備分期", "type": "expense",
                 "startMonth": _addm(M, -1), "amount": 2000, "totalAmount": 12000, "firstAmount": 2000,
                 "category": "雜支"}
        del split["perPerson"], split["headcount"]
        fixed = {**split, "id": "rule_fixed", "title": "每月房租", "amount": 3000, "totalMonths": 0, "startMonth": M}
        del fixed["totalAmount"], fixed["firstAmount"]
        seed = {"company_amortizations": {r["id"]: r for r in [split, fixed]},
                "settings": {"locks": {"months": [next_month], "log": []}}}
        ctx, p, errs = await new_page(b, seed, "window.__preset='google'; window.__isAdmin=true;")
        await p.wait_for_function("Object.keys(JSON.parse(localStorage.__mockdb).company_transactions || {}).length === 3")
        await p.click(".nav-btn[data-tab=amortization]")

        async def edit_amort(rule_id):
            await p.click(f'[data-edit-amort="{rule_id}"]')
            await p.locator("#amort-edit-amount:enabled").wait_for()

        async def save_amort():
            await p.click("#amort-edit-save")
            await p.locator("#amort-edit-modal").wait_for(state="hidden")

        original = (await mockdb(p))["company_transactions"]
        await edit_amort("rule_split")
        await p.fill("#amort-edit-amount", "3999")
        check("新總金額低於已入帳金額會擋下", await p.is_disabled("#amort-edit-save") and "多 $1" in await p.inner_text("#amort-edit-preview"))
        await p.fill("#amort-edit-amount", "10501")
        await p.fill("#amort-edit-months", "4")
        preview = await p.inner_text("#amort-edit-preview")
        check("預覽先扣掉已入帳金額，零頭放在剩餘首期", all(text in preview for text in ["$4,000", "$6,501", "$1,626", "$1,625"]), preview)
        await save_amort()
        data = await mockdb(p)
        rev = data["company_amortizations"]["rule_split"].get("revision", {})
        check("已入帳不變，鎖定月不排入新版分期", data["company_transactions"] == original and
              rev.get("months") == [_addm(first_open, offset) for offset in range(4)], rev)
        await p.locator('[data-amort-history="rule_split"] summary').click()
        history = await p.inner_text('[data-amort-history="rule_split"]')
        check("攤提卡可查看修改前後的金額和期數", "$12,000 → $10,501" in history and "剩餘期數 3 → 4 期" in history and "起生效" in history, history)

        await edit_amort("rule_fixed")
        await p.fill("#amort-edit-amount", "3500")
        await save_amort()
        data = await mockdb(p)
        check("每月固定從下一個可入帳月份調整", data["company_transactions"] == original and
              data["company_amortizations"]["rule_fixed"].get("revision", {}).get("rates") == {first_open: 3500})
        await p.locator('[data-amort-history="rule_fixed"] summary').click()
        history = await p.inner_text('[data-amort-history="rule_fixed"]')
        check("每月固定紀錄顯示月額變更", "每月金額 $3,000 → $3,500" in history and "剩餘期數" not in history, history)
        await p.click(".nav-btn[data-tab=overview]")
        await p.click("#btn-next-month")
        await p.click("#btn-next-month")
        projected = await p.inner_text("#transaction-list")
        check("總覽預估使用調整後的分期和每月金額", "$1,626" in projected and "$3,500" in projected, projected)

        from datetime import datetime
        await p.clock.set_fixed_time(datetime.fromisoformat(first_open + "-10T12:00:00"))
        await p.reload()
        await p.wait_for_function("id => !!JSON.parse(localStorage.__mockdb).company_transactions[id]", arg=f"auto_rule_fixed_{first_open}")
        data = await mockdb(p)
        new_rows = data["company_transactions"]
        check("到期照新金額入帳", new_rows.get(f"auto_rule_split_{first_open}", {}).get("amount") == 1626 and
              new_rows[f"auto_rule_fixed_{first_open}"]["amount"] == 3500 and
              f"auto_rule_split_{next_month}" not in new_rows and f"auto_rule_fixed_{next_month}" not in new_rows)
        await p.click(".nav-btn[data-tab=amortization]")
        await edit_amort("rule_split")
        await p.fill("#amort-edit-amount", "5626")
        check("總金額等於已入帳時預覽停止後續入帳", "停止後續入帳" in await p.inner_text("#amort-edit-preview"))
        await save_amort()
        data = await mockdb(p)
        check("停止後續入帳時保留原明細", data["company_transactions"] == new_rows and
              data["company_amortizations"]["rule_split"]["revision"]["months"] == [])
        await p.locator('[data-amort-history="rule_split"] summary').click()
        history = await p.inner_text('[data-amort-history="rule_split"]')
        check("重新載入後仍可查看歷次修改，最新在前", "停止後續入帳" in history and
              "$12,000 → $10,501" in history and history.index("停止後續入帳") < history.index("$12,000 → $10,501"), history)
        check("沒有 JS 錯誤（編輯攤提）", not errs, errs)
        await ctx.close()
        ctx, p, errs = await new_page(b, data)
        await staff_login(p)
        await p.click(".nav-btn[data-tab=amortization]")
        await p.get_by_text("設備分期", exact=True).wait_for()
        check("一般成員畫面沒有修改紀錄", await p.locator("[data-amort-history]").count() == 0)
        await ctx.close()

        # 支出分類排行
        ctx, p, errs = await new_page(b, {"company_transactions": {t["id"]: t for t in [_tx(1, "expense", 300), {**_tx(2, "expense", 700), "category": "房租"}]}})
        await staff_login(p)
        check("支出卡預設收起來", not await p.is_visible("#breakdown-list"))
        await p.click("#breakdown-card summary")
        txt = await p.inner_text("#breakdown-list")
        check("支出分類排行", txt.index("房租") < txt.index("食材") and "70%" in txt, txt)
        await ctx.close()
        await b.close()

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} 通過" + (f"，失敗：{', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)

asyncio.run(main())
