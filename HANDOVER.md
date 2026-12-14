# 公司雲端協作帳本：交接文件

> 給接手維護的人或 AI。先讀完「修改流程」和「不要做的事」再動手。

## 一、這是什麼

公司內部的多人記帳網站。老師們用手機記收入（學費、補助）和支出（食材、薪資、房租…），管理員看月結、年結、請款狀況。

| 項目 | 位置 |
|---|---|
| 網站 | https://dingtingdong.github.io/ledger/ （GitHub Pages，main 分支根目錄） |
| 程式碼 | https://github.com/DingTingdong/ledger （**公開專案**，不要放任何密碼或管理員 Gmail） |
| 資料庫 | Firebase 專案 `company-ledger-801d1`（Firestore + Authentication） |
| Firebase 控制台 | https://console.firebase.google.com/project/company-ledger-801d1 |

## 二、檔案結構

```
index.html                整個網站（HTML + 內嵌 CSS + 一段 <script type="module">）
manifest.webmanifest      加到主畫面用的設定
icons/                    主畫面圖示、奶蛙圖（mascot-happy / mascot-sad）
tools/build_css.py        重新產生 index.html 裡內嵌的 Tailwind 樣式
tests/smoke_test.py       自動測試（用假的 Firebase 跑主要功能）
tests/mocks/              測試用的假 Firebase 模組
firestore.rules.example   資料庫規則範本（真正的規則在 Firebase 控制台）
HANDOVER.md               本文件
```

沒有建置流程、沒有 npm 套件：`index.html` 直接放上 GitHub Pages 就是網站。Firebase SDK 從 `https://www.gstatic.com/firebasejs/10.14.1/` 用 ES module 載入。

## 三、修改流程（每次都照做）

1. 改 `index.html`。
2. 如果新增或改了 Tailwind class（例如 `text-xs`、`bg-[var(--paper)]`）：`python3 tools/build_css.py`（需要 Node.js，會用 npx 下載 tailwindcss v3）。
3. 跑測試：`python3 tests/smoke_test.py`（第一次要 `pip install playwright && python -m playwright install chromium`）。全部 PASS 才推。加 `--shots` 會在 `tests/screenshots/` 存各頁截圖。
4. `git push` 到 main。GitHub Pages 約 1～2 分鐘發布；手機有約 10 分鐘的快取，急著看可在網址後加 `?v=任意數字`。
5. 如果改到資料欄位或權限，**資料庫規則也要一起改**，並請管理員到 Firebase 控制台「Firestore Database → 規則」貼上、發布（見第六節）。

## 四、登入與權限

- **一般成員**：Firebase Auth 的「電子郵件/密碼」共用帳號 `ledger@company-ledger-801d1.app`。登入畫面選經手人名字＋輸入公司通行密碼（密碼在 Firebase 控制台 Authentication → 使用者 可重設）。同一台裝置換人按右上「換人」，不用再輸入密碼。
- **管理員**：Google 登入。哪個 Gmail 是管理員**只寫在資料庫規則的 `isAdmin()`**，網頁程式裡沒有。網頁靠讀取 `admin_probe/check` 判斷自己是不是管理員（讀得到＝是）。
  - 桌面 App（加到主畫面）模式下 Google 登入彈窗回不來，所以會引導先用 Chrome 登入一次；兩邊共用登入狀態。
  - 重新開啟時網路還沒好不會被登出（只有資料庫明確拒絕才登出）。
- `index.html` 的 `AUTH_MODE`：`"firebase"`（正式）或 `"pin"`（只比對前端 `COMPANY_PIN`，**只能搭配開放規則做測試**，不安全）。

| 動作 | 一般成員 | 管理員 |
|---|---|---|
| 看帳、記帳、匯出 CSV | ✅（記在自己名下） | ✅（可選記在誰名下，預設見設定） |
| 修改明細 | 24 小時內、未請款 | 都可以 |
| 刪除明細（軟刪除） | 24 小時內 | 都可以；可還原 |
| 請款（不可逆） | ✅ | ✅ |
| 改經手人、固定攤提規則、名單與分類、預算、看刪除紀錄與裝置紀錄 | ❌ | ✅ |
| 結帳鎖定／解除（鎖定月份不能新增、修改、刪除、改經手人；請款仍可） | ❌ | ✅ |

## 五、資料結構（Firestore）

### `company_transactions/{id}`：每一筆收支
- 文件 ID：手動 `tx_<時間>_<亂數>`；自動攤提 `auto_<規則ID>_<YYYY-MM>`（**格式不能改**，防重複扣款靠它）。
- 欄位：`id, type("income"|"expense"), amount, category, note, date("YYYY-MM-DD"), month("YYYY-MM"), createdBy(經手人名字), createdAt(ms), isAutoAmortization`
- 選用：`enteredBy`（實際按儲存的人）、`createdDevice/createdDeviceLabel`、`claimed/claimedBy/claimedAt`（請款，只能 false→true）、`deleted/deletedBy/deletedAt/...`（軟刪除）、`voided/...`（自動攤提作廢）、`editedBy/editedAt/editHistory[]`（修改紀錄）、`reassignedFrom/reassignedBy/reassignedAt`（管理員改經手人）、`amortizationId/postedBy`（自動攤提）。
- **從不真的刪除**（規則禁止）。畫面一律過濾 `deleted`、`voided`。

### `company_amortizations/{rule_...}`：固定攤提規則（管理員維護）
`title, amount, category, dayOfMonth(1-28), startMonth, totalMonths(0=不限), active, catchUpFrom, createdBy, createdAt`

### `settings/config`：名單與分類（管理員在「匯出與設定」頁維護）
`staffNames[], expenseCategories[], incomeCategories[], amortCategories[], categoryHints{分類:說明}, adminDefaultOwner, budgets{支出分類:每月預算}`
- 登入前也能讀（規則 `allow read: if true`），所以登入選單是最新的。
- 不存在時網頁用 `index.html` 裡的預設值，管理員第一次登入會自動建立。
- 規則的 `staffNames()` 也讀這份；檔案不存在時用預設 `['總務','人資','主任']`。

### `settings/locks`：結帳鎖定
`months[]`（已鎖定的 "YYYY-MM"）、`log[]`（{month, action:"lock"|"unlock", at}）。只有管理員能寫；規則的 `isLocked()` 讀這份。**不會自動鎖**，一定是管理員在總覽按「結帳鎖定這個月」。

### `access_log/{log_...}`：登入／換人紀錄（只能新增；管理員可讀、可清除 3 個月前的）

## 六、資料庫規則

- 真正生效的規則在 Firebase 控制台 → Firestore Database → 規則。`firestore.rules.example` 是同內容的範本，只把管理員 Gmail 換成 `YOUR_ADMIN_GMAIL`。
- 改規則時：從控制台複製目前規則 → 修改 → 用控制台的「規則遊樂場（Rules Playground）」測 → 發布。**範本也要同步更新**（但不要寫進真的 Gmail）。
- 網頁新增了寫入欄位卻沒改規則，症狀是畫面顯示「…失敗（permission-denied…）」。

## 七、重要機制（改之前先理解）

1. **只載入正在看的月份**：`subscribeMonth()` 用 `where("month","==",…)` 監聽；切月份才換。年度總覽、匯出整年／全部時才一次讀較多資料。不要改回「載入整個集合」，帳多了會超過免費額度。
2. **固定攤提自動入帳**（`runAmortizationCatchUp`）：任何人開網頁時，替每條規則補齊「起始月～本月」缺的期數。用固定文件 ID ＋ `runTransaction`（存在就不寫）＋規則禁止覆寫，三層保證多人同時開也不重複。只補到本月，未來月份只顯示「預計」。作廢的自動攤提文件仍存在，所以不會被補回。
3. **軟刪除**：刪除只是加 `deleted:true`；管理員在「刪除紀錄」可還原。
4. **本機快取**：Firestore `persistentLocalCache`，打開時先顯示上次資料；**登出時 `clearIndexedDbPersistence` 清掉**（共用裝置安全）。
5. **離線寫入**：`withOfflineTimeout()` 超過 5 秒先回 `"pending"`，提示「尚未連線，連上網路後會自動同步」，按鈕不會卡住。
6. **樣式**：Tailwind 在 `tools/build_css.py` 事先產生後內嵌在 `<style id="tw-css">`（標記 `TAILWIND:START/END` 之間）。顏色用 CSS 變數（`--paper --surface --ink --muted --income --expense --stamp …`），深色模式在 `@media (prefers-color-scheme: dark)` 換變數值。
7. **金額字太長**：`fitNumbers()` 自動縮字級，標籤維持橫排。
8. **奶蛙**：本月有收支時顯示；盈餘 > 0 開心，否則煩惱。
9. **結帳鎖定**：`isMonthLocked()` 擋住畫面上的新增／修改／刪除／改經手人／還原；自動攤提也不補扣已鎖月份；資料庫規則 `isLocked()` 再擋一次。
10. **常用項目**：存在各裝置的 `localStorage["company_ledger_801d1_quick"]`（不上雲端），每次儲存累計次數，記一筆頁顯示前 8 個；點了只帶入類型、分類、摘要（不帶金額，價格每次不同）；「整理」可刪。
11. **月報**：`buildMonthReport()` 產生 HTML 放進 `#print-report`，用 `@media print` 只印這塊，再 `window.print()`（手機可選「存成 PDF」）。
12. **預算**：`BUDGETS` 來自設定檔；總覽「本月預算」卡 8 成以上橘色、超過紅色；記一筆的分類說明會顯示剩餘預算。
13. **月份切換**：月份列與摘要卡可左右滑動；不在本月時出現「回到本月」。
14. **未請款依經手人**：總覽摘要卡的未請款區塊列出每人筆數與金額，點某人＝篩選「未請款＋該經手人」（`state.personFilter`）；年度總覽有整年版本並顯示每人最早一筆未請款的日期。
15. **跨月份搜尋**：搜尋框下方「只搜這個月／搜尋全部月份」。切到全部月份時才對整個 `company_transactions` 開一個 `onSnapshot`（`state.unsubAll`、結果放 `state.allDocs`），清空搜尋或切回本月就關掉，平常不讀整個集合。找某筆一律用 `findTx(id)`（先找本月、再找 `allDocs`），不要直接 `state.transactions.find`。
16. **年度收支長條圖**：`renderYearChart()` 畫 SVG，收入往上、支出往下（用位置區分，不只靠紅綠色，色盲也看得出）；點／滑到某月顯示提示。
17. **金額欄算式**：`#tx-amount`、`#edit-amount` 是 `type="text" inputmode="decimal"`，可打 `120+80+45`；`calcAmount()` 自己解析（只認數字、+ − × ÷、括號，支援全形與千分位逗號，**不用 eval**），結果四捨五入到小數 2 位；看不懂回傳 `NaN` 並擋下儲存。記一筆頁有 + − × ÷ ⌫ 按鈕（手機數字鍵盤沒有 +），輸入框右側即時顯示「= $245」。
18. **複製一筆**：修改視窗的「複製」把類型、分類、摘要、金額帶到記一筆頁，日期是今天；管理員會連「記在誰名下」一起帶。不會自動存，使用者確認後按儲存。
19. **奶蛙心情**：`renderMascot(net)` 依本月結餘分 7 層：還沒記帳（記帳本）、大賺（≥ 大賺線，金光＋金幣）、有賺、剛好打平（記帳本）、有點虧（冒汗）、快破產（虧到破產線 7 成，發抖）、破產（≤ −破產線，黑白＋烏雲＋破產章）。圖檔 `icons/mascot-happy|sad|books.webp`；特效是 CSS／SVG，`prefers-reduced-motion` 時不動。門檻存在 `settings/config.mascotLevels {broke, rich}`，設定頁「奶蛙心情」可改。想換新圖：同尺寸去背 webp 放進 `icons/`，改 `MASCOT_TIERS` 的 `img`。 **目前特效已關閉**（`MASCOT_FX = false`，相關 CSS 也拿掉了），只換圖和一句話，等新的奶蛙圖。
20. **完整備份／還原**（管理員，匯出頁）：備份＝一個 JSON（全部明細含刪除紀錄、固定攤提、`settings/config`、`settings/locks`）。下載後把時間寫進 `config.lastBackupAt`，超過 30 天沒備份，管理員總覽頂端會提醒。還原只「新增不存在的文件」（多帶 `restoredFromBackup`），不會覆蓋現有資料；可重複按。需要規則裡的兩段「從完整備份還原」。
21. **支出花在哪**：總覽的分類排行（最多 6 項，其餘併成「其他」），和上個月比較。上個月只在需要時讀一次（`prevMonthCache`，2 分鐘內不重讀）。點分類＝用分類名稱搜尋。
22. **設定頁防誤觸**：名單與分類的刪除鈕、新增欄只在按「增減名單」（`cfgEditing`）後出現；有刪除時，按儲存會先列出要刪的項目再確認；「放棄修改」只在有改動時出現，也要確認。「從備份還原」收在折疊區塊裡，選檔後還會再確認一次。
23. **匯出頁月份**：月報、本月 CSV、全年 CSV 都跟著目前選的月份（`state.currentYear/Month`）；匯出頁有自己的 ‹ › 可切換，和總覽同步。按鈕文字由 `updateExportLabels()` 更新。

## 八、常見狀況處理

| 狀況 | 原因／做法 |
|---|---|
| 畫面紅色橫幅「雲端資料庫連線受阻」、permission-denied | 規則沒發布或跟程式不一致。看第六節。 |
| 一般成員登不進去 | 密碼錯（控制台重設 `ledger@…` 的密碼）或 Authentication 沒啟用「電子郵件/密碼」。 |
| 管理員 Google 登入跳錯誤 | Authentication → 設定 → 授權網域 要有 `dingtingdong.github.io`；Google 登入方式要啟用。 |
| 更新後手機還是舊版 | 快取約 10 分鐘；完全關掉 App 再開，或網址加 `?v=數字`。 |
| 每次都要重新輸入密碼 | 多半是在 LINE 內建瀏覽器開；改用 Chrome／Safari 並加到主畫面。 |
| 要新增老師或分類 | 管理員到「匯出與設定 → 經手人與分類」，不用改程式。 |
| 要換管理員 Gmail | 只改規則 `isAdmin()` 裡的 email 並發布。 |

## 九、不要做的事

- 不要放回 `cdn.tailwindcss.com`（手機上非常慢）。
- 不要把管理員 Gmail、密碼寫進任何提交到 GitHub 的檔案。
- 不要改文件 ID 格式、不要真的刪除帳目、不要讓請款能改回未請款。
- 不要一開頁就讀整個 `company_transactions`。
- 不要拆成多檔或加建置流程，除非使用者同意（他是直接透過 GitHub 更新的）。

## 十、已知限制

- 讀取量估算（Firebase 免費額度每天 5 萬次讀取）：每次打開 ≈ 本月筆數＋全部自動攤提筆數＋規則數。3 個人、每天各開 10 次、每月 100 筆、3 條攤提跑 10 年 ≈ 每天 1.5 萬次，仍在免費額度內。用「搜尋全部月份」或「匯出全部」時才會讀整個帳本。

- 一般成員共用一個帳號，資料庫分不出總務、人資、主任誰是誰；靠「裝置與使用過的名字」與刪除紀錄事後追查。
- 收據照片沒有做（Firebase Storage 需付費方案）。
- 這裡的自動測試用假 Firebase，測不到資料庫規則；規則要在控制台的規則遊樂場測。
- 常用項目存在各裝置，換手機或清除瀏覽器資料會重新累積。
