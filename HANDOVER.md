# 公司雲端協作帳本：交接文件

> 給接手維護的人或 AI。先讀完「零、接手須知」「修改流程」和「不要做的事」再動手。

## 零、接手須知（2026-12-16 整理）

### 固定攤提編輯

- 管理員可在固定攤提清單按「編輯」。一般分期輸入新總金額及剩餘期數，扣除已入帳且未作廢的金額，再把餘額分成整數，零頭放在剩餘第一期。總金額等於已入帳金額時停止後續分期，較低則不能儲存。規則有修訂後，以修訂的月份清單補記和預估；編輯時會跳過鎖定月份。
- 每月固定從下一個可入帳的月份採用新金額。註冊費分期仍用「人數異動」調整。
- 調整保存在原規則的 `revision`。已入帳明細、原規則金額及文件 ID 保留。儲存需要連線，由交易重新確認入帳明細和結帳鎖定狀態。新版 `firestore.rules.example` 要發布後才可儲存編輯，並會阻擋舊分頁以調整前的金額入帳。
- 每次儲存同時在 `revisionHistory` 新增一筆修改紀錄。管理員可在攤提卡片展開查看時間、前後金額、剩餘期數和生效月份。功能上線前的修改沒有紀錄。

### 目前狀態
- 功能都做完並上線，最後一版是 main 分支最新提交；`tests/smoke_test.py` **69/69 通過**（全部跑完約 4～5 分鐘）。
- 2026-12-16 下午加了 `tools/ui_audit.py`（和強勢股雷達同一套檢查），第一次跑抓到並修好：年度長條圖數字太小（約 7～9px）、分類列和明細備註可點範圍太小、11px 說明字、36px 按鈕、還沒請款名單排得參差、幾處句尾孤字。
- 沒有做到一半的修改，也沒有已知 BUG。2026-12-16 做過全站檢查：一般成員／管理員、寬度 320／360／412、淺色／深色，四個分頁和視窗都沒有跑版或 JS 錯誤。
- 最近新增的（細節見後面「重要機制」19～23 與「資料結構」）：
  - 固定攤提改成填**總金額＋月數**自動算（每期整數、零頭放第一期）；可選**支出／收入**、**分期／每月固定**。
  - 收入分期用「**每人金額 × 人數**」（例如註冊費 18,000／人），並可記「**人數異動**」（中途加入按剩下月數算、提早離開填退多少），**不記學生名字**。
  - 奶蛙 7 張圖依本月盈虧切換；完整備份／還原；支出分類排行；設定頁防誤觸；金額欄算式；複製一筆；跨月份搜尋；年度長條圖。

### 接手第一件事：確認資料庫規則是不是最新版
最新規則（2026-12-16 交給使用者，`firestore.rules.example` 已同步）比舊版多了三樣：
1. 「從完整備份還原」兩段（明細、固定攤提，帶 `restoredFromBackup` 才放行）。
2. 自動攤提明細可以是**收入**（舊版只准支出）。
3. 固定攤提可以更新 `changes, changeSeq, updatedBy, updatedAt`（人數異動）。

**使用者有沒有到 Firebase 發布，還沒確認。** 沒發布時：從備份還原會「幾筆失敗」；收入攤提每月入帳會失敗（下次開啟會重試，不會漏）；人數異動按儲存會出現權限錯誤。請先問使用者，或請他把 Firebase 上目前的規則貼給你比對。
- 真正的規則檔（含管理員 Gmail）**不在 GitHub**。要改規則，請使用者從 Firebase 控制台複製目前的規則給你，改完交回給他貼上、發布；交回時不要把 Gmail 寫進專案任何檔案。

### 還沒做、使用者沒要求就不要做
- **固定收入**：已併入固定攤提（「這是：收入」＋「每月固定」），不用另外做。
- 收據照片：需要 Firebase 付費方案。
- 破產奶蛙圖（`mascot-broke.webp`）去背時，旁邊兩隻小蒼蠅沒保留下來；使用者還沒回覆要不要補。

### 使用者的習慣（很重要）
- 使用者是公司**總務**，也是這個網站的**管理員**。「管理員」是網站角色，不是公司職稱。用繁體中文溝通。
- 說明要**短、白話、有條理**，不要長篇技術解釋（他會說「弄得那麼麻煩」）。畫面上的說明文字也要短，一行講完（2026-12-16 已全站精簡過，新增文字請照同樣風格）。
- 他不懂程式，提出的需求常是業務上的（例如「註冊費攤 6 個月」「有人中途離開」）。先用例子講清楚做法、問清楚收費規則，再動手；設計要簡單，**不要讓他打一堆資料**（例如他拒絕了逐一輸入學生名字的方案）。
- **很明顯的東西不要放說明或提示**（他圈過：攤提頁頂端的說明卡、「記在誰名下」標籤、備註欄的「例如：…」都拿掉了）。用詞要像正式帳本、台灣用語：「選填」不是「可不填」；「備註」不是「摘要」；總覽的分類統計叫「支出」，預設收起來，點開才看。不要有「上月沒有」這種不通順的字。
- 用詞統一：「結餘」（不用盈餘）、年月寫「2026 年 12 月」（數字兩邊空格、月份不補 0）、金額欄標籤不加 ($)／(TWD)、按鈕寫「… CSV」不加括號。
- **不要讓鍵盤自己跳出來**：打開記一筆、點常用項目、儲存再記一筆都不自動聚焦金額欄；算式按鈕用 `pointerdown` 的 `preventDefault` 保持原本的鍵盤狀態。
- 他會用手機截圖圈出問題。這裡只能用電腦版 Chrome 測，**手機原生控制項（日期、下拉選單）看不出差異**，改完請他用手機看一下。
- UI 要「時尚、現代、好看」，沒有其他指定樣式。
- **不要自己加他沒要求的東西。** 例如奶蛙旁的文字泡泡、圖片的替代文字（alt）、金光烏雲之類的特效，都是他要求拿掉的；奶蛙現在只有圖，`<img alt="">`，**不要加回去**。
- 意思不明確時先問清楚再改（曾把「不用這個，拿掉」誤會成「不用拿掉」）。
- 每次改完會要「確保修好 BUG」：改完跑測試，淺色、深色都截圖看過才推。

### 使用者定下的規則（不要改）
- 一般成員**不能改經手人**；只有管理員能改。
- 管理員記帳時「記在誰名下」預設是**總務**（使用者本人）。
- 一般成員登入：下拉選名字（總務／人資／主任，可在設定頁增減）＋輸入**公司共用密碼**（他不要每人各一個帳號，因為大家一直問他密碼）。管理員用 Google 登入。
- **結帳鎖定一定由管理員手動按**，絕對不能月份一過就自動鎖。
- 常用項目一鍵記帳**不帶金額**（同樣東西價格每次不同）。
- 攤提每期都要是**整數**，零頭放在**第一期**。
- 註冊費不記學生名字（隱私）；退費金額每次由管理員自己填（他們有「滿幾個月退多少」的規定，不要寫死在程式裡）。
- 「尚未請款」打勾＝未請款；按「儲存，再記一筆」時，下一筆支出沿用勾選狀態。請款不可逆。
- 登入後可在「記一筆」直接拍照，或一口氣選多張、逐張核對。相機拍的影像只存在記憶體，按下快門後關閉相機，辨識完釋放影像。臺灣電子發票先讀左邊 QR Code 的日期與總額，時間及非電子發票用本機 Tesseract，首次載入辨識資料需要連線。只帶入日期、時間、總金額，確認儲存才記帳，時間另存為選填欄位 `receiptTime`。

### 工作方式
- 改完直接推到 GitHub `main`（使用者授權過），GitHub Pages 約 1～2 分鐘更新。
- 使用者看不到程式；回報時講他會看到什麼變化，以及**要不要改資料庫規則**（每次都要明講）。
- 給使用者看的維護說明書是另外一份 Claude 文件「公司帳本維護說明書」（每月例行、加人、換密碼、出事怎麼辦、免費額度），內容如果跟程式不一致要一起更新，或請使用者自己改。

### 測試環境備忘
- `tests/mocks/` 是假的 Firebase：資料存在瀏覽器 `localStorage["__mockdb"]`。
- 假 Firebase 的開關：`window.__isAdmin=true` 是管理員，`window.__preset='google'` 是已用 Google 登入，`window.__hang=true` 模擬斷網；一般成員的測試密碼是 `staffpw`。
- 假 Firebase 測不到資料庫規則；規則要在 Firebase 控制台的「規則遊樂場」測。

### 奶蛙圖片
- 七張圖都是使用者用其他 AI 畫圖工具畫好給的（Claude 不能畫這種圖），再去背成 webp。
- 要換圖：把新圖去背、縮成約 320×400，用同樣的檔名覆蓋 `icons/mascot-<名稱>.webp`。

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
icons/                    主畫面圖示、奶蛙圖（mascot-books / rich / profit / even / loss / danger / broke）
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
3. 跑 UI 驗收：`python3 tools/ui_audit.py`（淺色／深色 × 320／390，登入頁、成員與管理員四個分頁、年度總覽、修改／換人／確認視窗；檢查對比、字級、輸入框 16px、可點範圍、超出畫面、JS 錯誤、負號、句尾孤字、小標籤排不成一排、文字重疊）。要顯示「沒有問題」，截圖在 /tmp/ledger_audit/ 要親自看。
4. 跑測試：`python3 tests/smoke_test.py`（第一次要 `pip install playwright && python -m playwright install chromium`）。全部 PASS 才推。加 `--shots` 會在 `tests/screenshots/` 存各頁截圖。
5. `git push` 到 main。GitHub Pages 約 1～2 分鐘發布；手機有約 10 分鐘的快取，急著看可在網址後加 `?v=任意數字`。
6. 如果改到資料欄位或權限，**資料庫規則也要一起改**，並請管理員到 Firebase 控制台「Firestore Database → 規則」貼上、發布（見第六節）。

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
| 改經手人、固定攤提規則（含人數異動）、名單與分類、預算、奶蛙門檻、備份還原、看刪除紀錄與裝置紀錄 | ❌ | ✅ |
| 結帳鎖定／解除（鎖定月份不能新增、修改、刪除、改經手人；請款仍可） | ❌ | ✅ |

## 五、資料結構（Firestore）

### `company_transactions/{id}`：每一筆收支
- 文件 ID：手動 `tx_<時間>_<亂數>`；自動攤提 `auto_<規則ID>_<YYYY-MM>`（**格式不能改**，防重複扣款靠它）。
- 人數異動的調整明細：`auto_<規則ID>_v<changeSeq>_<YYYY-MM>`，`amortizationId = <規則ID>_v<changeSeq>`、另帶 `amortRuleId = <規則ID>`；收入或支出（退費超過未認列部分時是支出）。
- 欄位：`id, type("income"|"expense"), amount, category, note, date("YYYY-MM-DD"), month("YYYY-MM"), createdBy(經手人名字), createdAt(ms), isAutoAmortization`
- 選用：`enteredBy`（實際按儲存的人）、`createdDevice/createdDeviceLabel`、`claimed/claimedBy/claimedAt`（請款，只能 false→true）、`deleted/deletedBy/deletedAt/...`（軟刪除）、`voided/...`（自動攤提作廢）、`editedBy/editedAt/editHistory[]`（修改紀錄）、`reassignedFrom/reassignedBy/reassignedAt`（管理員改經手人）、`amortizationId/postedBy`（自動攤提）。
- **從不真的刪除**（規則禁止）。畫面一律過濾 `deleted`、`voided`。

### `company_amortizations/{rule_...}`：固定攤提規則（管理員維護）
`title, amount, category, dayOfMonth(1-28), startMonth, totalMonths(0=不限), active, catchUpFrom, createdBy, createdAt`
- 分期攤提另有 `totalAmount`（總金額）、`firstAmount`（第 1 期金額）。建立時只填總金額＋月數：`amount = floor(總金額 ÷ 月數)`，`firstAmount = 總金額 − amount × (月數 − 1)`，所以每期都是整數、零頭在第一期（使用者要求）。入帳金額一律用 `periodAmount(rule, period)`。「每月固定」（房租）沒有 `totalAmount`，`totalMonths = 0`。
- 攤提規則有 `type`：`expense`（預設，舊規則沒有這欄＝支出）或 `income`（例如註冊費分月認列）。收入分期用「每人金額 × 人數」，另存 `perPerson`、`headcount`，`totalAmount = perPerson × headcount`。自動入帳的明細 `type` 跟著規則。收入攤提的分類用收入分類。
- 規則：自動攤提明細原本只准支出，2026-12-15 改成收入也可以（交給使用者發布；是否已發布未確認）。沒發布時建收入攤提，入帳會失敗並在下次開啟時重試。
- **註冊費人數異動**（2026-12-16）：收入分期規則（有 `perPerson`）可在清單按「人數異動」記「幾月加入／離開幾人、退多少」，存在規則的 `changes[]`（`{id, month, delta, refund}`）和 `changeSeq`。**不記學生名字**（使用者明確說太複雜又有隱私問題）。
  - 算法（`hcExpectedNet`）：每人每月 `b = floor(每人金額/月數)`，零頭在第 1 期；中途加入按剩下月數收 `round(每人金額×剩下月數/月數)`，差額放加入那個月；離開那個月還算在內、下個月起不算；每人沒記的是 `b×(月數−當期)`，減掉退費後在離開那個月補記，退太多的差額記成支出。
  - 入帳（`reconcileHeadcountMonth`）：每個到期月份算「應記淨額 − 已記淨額」，有差就補一筆（第一筆用一般 ID `auto_<規則>_<月>`，之後的調整用 `auto_<規則>_v<changeSeq>_<月>`，並帶 `amortRuleId`）。所以事後補登、刪除異動都會自動調整；被管理員作廢過的月份不自動動。鎖定月份不能加或刪影響到它的異動。
  - 自動入帳要等 `settings/locks` 從伺服器讀到（`state.locksFromServer`）才跑，避免趁鎖定還沒載入就寫進已鎖定的月份；解除鎖定後會立刻補記。
  - 規則：`company_amortizations` 多一段 update，只准改 `changes, changeSeq, updatedBy, updatedAt`（同日交給使用者，是否已發布未確認）。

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
- 規則重點：經手人必須是名單裡的名字；一般成員修改限 24 小時內且未請款、刪除限 24 小時內，不能改經手人；鎖定月份全部擋（請款除外）；請款只能 false→true；任何文件都不能真的刪除；`settings/config` 任何人可讀（登入選單要用），只有管理員可寫；管理員可「從完整備份還原」補回不存在的文件。

## 七、重要機制（改之前先理解）

1. **只載入正在看的月份**：`subscribeMonth()` 用 `where("month","==",…)` 監聽；切月份才換。年度總覽、匯出整年／全部時才一次讀較多資料。不要改回「載入整個集合」，帳多了會超過免費額度。
2. **固定攤提自動入帳**（`runAmortizationCatchUp`）：任何人開網頁時，替每條規則補齊「起始月～本月」缺的期數。用固定文件 ID ＋ `runTransaction`（存在就不寫）＋規則禁止覆寫，三層保證多人同時開也不重複。只補到本月，未來月份只顯示「預計」。作廢的自動攤提文件仍存在，所以不會被補回。
3. **軟刪除**：刪除只是加 `deleted:true`；管理員在「刪除紀錄」可還原。
4. **本機快取**：Firestore `persistentLocalCache`，打開時先顯示上次資料；**登出時 `clearIndexedDbPersistence` 清掉**（共用裝置安全）。
5. **離線寫入**：`withOfflineTimeout()` 超過 5 秒先回 `"pending"`，提示「尚未連線，連上網路後會自動同步」，按鈕不會卡住。
6. **樣式**：Tailwind 在 `tools/build_css.py` 事先產生後內嵌在 `<style id="tw-css">`（標記 `TAILWIND:START/END` 之間）。顏色用 CSS 變數（`--paper --surface --ink --muted --income --expense --stamp …`），深色模式在 `@media (prefers-color-scheme: dark)` 換變數值。
7. **金額字太長**：`fitNumbers()` 自動縮字級，標籤維持橫排。
8. **奶蛙**：見第 19 點。
9. **結帳鎖定**：`isMonthLocked()` 擋住畫面上的新增／修改／刪除／改經手人／還原；自動攤提也不補扣已鎖月份；資料庫規則 `isLocked()` 再擋一次。
10. **常用項目**：存在各裝置的 `localStorage["company_ledger_801d1_quick"]`（不上雲端），每次儲存累計次數，記一筆頁顯示前 8 個；點了只帶入類型、分類、摘要（不帶金額，價格每次不同）；「整理」可刪。
11. **月報**：`buildMonthReport()` 產生 HTML 放進 `#print-report`，用 `@media print` 只印這塊，再 `window.print()`（手機可選「存成 PDF」）。
12. **預算**：`BUDGETS` 來自設定檔；總覽「本月預算」卡 8 成以上橘色、超過紅色；記一筆的分類說明會顯示剩餘預算。
13. **月份切換**：月份列與摘要卡可左右滑動；不在本月時出現「回到本月」。
14. **未請款依經手人**：總覽摘要卡的未請款區塊列出每人筆數與金額，點某人＝篩選「未請款＋該經手人」（`state.personFilter`）。管理員可在當月、未輸入搜尋字串時按「全部結清」，核對筆數與金額後確認，符合的明細會用同一個時間標為已請款。已鎖定月份也可請款。年度總覽有整年版本並顯示每人最早一筆未請款的日期。
15. **跨月份搜尋**：搜尋框下方「只搜這個月／搜尋全部月份」。切到全部月份時才對整個 `company_transactions` 開一個 `onSnapshot`（`state.unsubAll`、結果放 `state.allDocs`），清空搜尋或切回本月就關掉，平常不讀整個集合。找某筆一律用 `findTx(id)`（先找本月、再找 `allDocs`），不要直接 `state.transactions.find`。
16. **年度收支長條圖**：`renderYearChart()` 畫 SVG，收入往上、支出往下（用位置區分，不只靠紅綠色，色盲也看得出）；點／滑到某月顯示提示。
17. **金額欄算式**：`#tx-amount`、`#edit-amount` 是 `type="text" inputmode="decimal"`，可打 `120+80+45`；`calcAmount()` 自己解析（只認數字、+ − × ÷、括號，支援全形與千分位逗號，**不用 eval**），結果四捨五入到小數 2 位；看不懂回傳 `NaN` 並擋下儲存。記一筆頁有 + − × ÷ ⌫ 按鈕（手機數字鍵盤沒有 +），輸入框右側即時顯示「= $245」。
18. **複製一筆**：修改視窗的「複製」把類型、分類、摘要、金額帶到記一筆頁，日期是今天；管理員會連「記在誰名下」一起帶。不會自動存，使用者確認後按儲存。
19. **奶蛙心情**：`renderMascot(net)` 依本月結餘換 7 張圖：還沒記帳 `books`、大賺 `rich`（≥ 大賺線）、有賺 `profit`、剛好打平 `even`、有點虧 `loss`、快破產 `danger`（虧到破產線 7 成）、破產 `broke`（≤ −破產線）。圖檔 `icons/mascot-<名稱>.webp`（去背、約 320×400）。門檻存在 `settings/config.mascotLevels {broke, rich}`，設定頁「奶蛙心情」可改。換圖：同名覆蓋 webp 即可；新增狀態要改 `mascotTier()` 與 `MASCOT_TIERS`。
20. **完整備份／還原**（管理員，匯出頁）：備份＝一個 JSON（全部明細含刪除紀錄、固定攤提、`settings/config`、`settings/locks`）。下載後按「已存好」才寫入 `config.lastBackupAt`，等雲端確認才更新備份日期。還在等待同步時，總覽與匯出頁會顯示提示；超過 30 天未備份時，管理員總覽頂端會提醒。還原只「新增不存在的文件」（多帶 `restoredFromBackup`），不會覆蓋現有資料；可重複按。需要規則裡的兩段「從完整備份還原」。
21. **支出花在哪**：總覽的分類排行（最多 6 項，其餘併成「其他」），和上個月比較。上個月只在需要時讀一次（`prevMonthCache`，2 分鐘內不重讀）。點分類＝用分類名稱搜尋。
22. **設定頁防誤觸**：名單與分類的刪除鈕、新增欄只在按「增減名單」（`cfgEditing`）後出現；有刪除時，按儲存會先列出要刪的項目再確認；「放棄修改」只在有改動時出現，也要確認。「從備份還原」收在折疊區塊裡，選檔後還會再確認一次。
23. **匯出頁月份**：月報、本月 CSV、全年 CSV 都跟著目前選的月份（`state.currentYear/Month`）；匯出頁有自己的 ‹ › 可切換，和總覽同步。按鈕文字由 `updateExportLabels()` 更新。
24. **固定攤提表單**：「這是」支出／收入 × 「攤提方式」分期／每月固定。分期支出填總金額＋月數；分期收入填每人金額＋人數＋月數；每月固定填每月金額（沒有結束日）。下方即時預覽。收入的分類用收入分類，支出用「固定攤提分類」。人數異動與算法見「資料結構」的 `company_amortizations`。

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
- 日期／月份欄的箭頭是自己用 CSS 畫的（`appearance:none` + 背景 SVG）；不要拿掉，手機內建的箭頭位置會歪。這裡的電腦版 Chrome 測不出手機原生控制項的樣子。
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
