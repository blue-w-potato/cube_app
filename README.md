# 智慧方塊解題診斷器

用藍牙魔術方塊記錄每一步，告訴你一次解題的時間花在哪裡，並用 3D 重播整個過程。

Windows 桌面程式，不需要網路。成績只存在自己的電腦上，不會上傳。

![歷史重播：左邊是統計與紀錄清單，右邊是 3D 方塊與七個階段的秒數](docs/images/replay.png)

<sub>本頁截圖使用程式產生的模擬紀錄，不是真人成績。</sub>

## 功能

- **階段診斷**：把一次解題拆成十字、四組 F2L、OLL、PLL，分別列出轉動與停頓的時間。
- **統計**：AO5、AO12、AO50、AO100 的目前與最佳、總平均、TPS、歷史最快。
- **分析圖表**：步數、單次成績、AO、TPS、停頓時間與四個階段，都能看成績趨勢（折線圖）與成績分布（長條圖）。
- **進步幅度與穩定度**：用線性回歸看平均每 10 次快多少，以及每次成績通常離趨勢線多遠。
- **3D 重播**：播放、逐步前進後退、拖曳時間軸，或點一個階段直接跳過去；也可以列出整次還原的每一步，點一步就跳到那裡。
- **即時同步**：轉動手上的方塊，或把整顆翻過來，畫面都跟著動。重播也會照當時的拿法轉，不想要時可以關掉。
- **完整練習流程**：引導打亂 → 自動就緒 → 轉第一步開始計時 → 還原時停錶、診斷、存檔。轉錯打亂步驟時，會提示怎麼轉回來。
- **紀錄管理**：可以刪除紀錄，刪掉的會留一份備份。
- **深色與淺色主題**：可以自己選，也可以跟著 Windows 切換。

![即時解題：上方是同步中的方塊，下方是打亂步驟與上一次的診斷](docs/images/solve.png)

![分析：100 次模擬成績的趨勢圖，加上回歸線、進步幅度與穩定度](docs/images/analysis.png)

![深色主題：左上角展開外觀選單，可以選裝置、深色或淺色主題](docs/images/dark.png)

## 開始使用

1. 到 [Releases](https://github.com/blue-w-potato/cube_app/releases) 下載 `CubeApp-windows.zip`。
2. 解壓縮整個資料夾，點兩下 `CubeApp.exe`。
3. Windows 若顯示「已保護您的電腦」，是因為程式沒有數位簽章；選「其他資訊」→「仍要執行」。

需要：

- **威龍 WCU_MY32** 智慧方塊，目前只支援這一款
- 有藍牙的 64 位元 Windows 10 或 11 電腦
- WebView2 Runtime（Windows 11 已內建）

打開電腦的藍牙，轉一下方塊讓它醒來，再切到「即時解題」。方塊請拿**黃色朝上、綠色朝前**，畫面上的步驟都以這個拿法為準。連上後會請你把方塊平放在桌上、綠色朝自己，讓畫面的朝向和手上一致；朝向跑掉時按「對齊正面」。30 秒內沒有連上會自動停止，按「連線」可以再試；用完可以按「中斷連線」。

## 架構

```mermaid
flowchart TD
    main["main.py<br/>組裝所有元件"]
    ui["ui<br/>視窗、畫面、給 JavaScript 的介面"]
    sources["sources<br/>藍牙連線與封包解析"]
    storage["storage<br/>讀寫解題紀錄與主題"]
    core["core<br/>方塊規則、階段拆解、解題流程、統計"]

    main -.-> ui
    main -.-> sources
    main -.-> storage
    ui --> core
    sources --> core
    storage --> core
```

箭頭表示「認識、會使用」。核心不知道藍牙、檔案和畫面的存在，外圍三個部分也互不認識，只有 `main.py` 負責把它們接起來。這條規則由[自動測試](tests/test_architecture.py)檢查，違反就會失敗。

一次轉動的旅程：

```mermaid
sequenceDiagram
    participant 方塊
    participant sources
    participant core
    participant ui
    方塊->>sources: 加密的藍牙封包
    sources->>sources: 解密，補回遺失的步
    sources->>core: 轉了哪一面、什麼時候
    core->>core: 更新方塊與解題流程
    ui->>core: 每 30 毫秒詢問進度
    core-->>ui: 新的轉動與計時
    ui->>ui: 播放 3D 動畫
```

## 幾個值得一看的地方

- **打亂引導**（[core/scramble.py](core/scramble.py)）：只維護一份「還要轉什麼」的清單。每轉一步，就把它的反向放進清單再合併抵銷。轉對、轉反、轉錯面、180 度分兩次轉，全部由這一條規則處理。
- **藍牙掉封包**（[sources/turn_tracker.py](sources/turn_tracker.py)）：每個封包都附有最近 5 步，漏掉 5 步以內可以補回；超過就重新詢問方塊的樣子，不猜測。解題途中補不回來時，這次成績作廢，不留下錯誤的秒數。
- **階段拆解**（[core/stages.py](core/stages.py)）：由每一次轉動之後的方塊狀態判斷進度，不需要使用者標記，也不限定用哪些公式。
- **推算使用者的方向**（[core/front.py](core/front.py)）：陀螺儀只知道哪邊是上，不知道使用者坐在哪一邊。由整次解題的拿法推算，所以重播不需要另外校正，也能順便修正慢慢的偏移。
- **假方塊**（[core/cube_source.py](core/cube_source.py)）：真方塊與測試用的假方塊遵守同一個約定，所以整個流程不用硬體也能自動測試。

## 從原始碼執行

需要 Python 3.14。

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python main.py
```

| 要做的事 | 指令 |
|---|---|
| 執行測試 | `.venv\Scripts\python -m pytest` |
| 打包執行檔 | `.venv\Scripts\python -m tools.build_exe` |

執行檔的個人紀錄存在 `%LOCALAPPDATA%\CubeApp`，從原始碼執行時則存在專案的 `user_data`，兩邊互不影響。刪除的紀錄會移到同一個資料夾的 `deleted.jsonl`，選擇的主題存在 `theme.txt`。

AO 的算法是去掉最快與最慢各 5%（無條件進位）再平均。

步數依 WCA 的 [OBTM](https://www.worldcubeassociation.org/regulations/#12a5) 估算：一個外層不論轉 90 或 180 度都算 1 步。方塊把 R2 回報成兩次 R，所以同一面同方向的兩次轉動，間隔短於 0.18 秒算 1 步（R2），否則算 2 步；中間只夾著對面的轉動也一樣（M2 算 2 步）。0.18 秒是自訂門檻，可能判斷錯，因此這不是官方步數。

## 開發方式

分成十六代漸進開發，與 AI（Claude Code）協作。每一代都先寫規格、再寫測試、最後實作，並逐項驗收；規格保留在 `specs/`：

1. [歷史重播](specs/01-歷史重播.md)
2. [階段拆解](specs/02-階段拆解.md)
3. [即時連線](specs/03-即時連線.md)
4. [完整解題流程](specs/04-完整解題流程.md)
5. [作品集包裝](specs/05-作品集包裝.md)
6. [統計與紀錄管理](specs/06-統計與紀錄管理.md)
7. [固定拿法與還原後換題](specs/07-固定拿法與還原後換題.md)
8. [取消連線與分析頁](specs/08-取消連線與分析頁.md)
9. [外觀主題](specs/09-外觀主題.md)
10. [進步幅度與穩定度](specs/10-進步幅度與穩定度.md)
11. [以現在的樣子為準](specs/11-以現在的樣子為準.md)
12. [審查後的修正](specs/12-審查後的修正.md)
13. [分辨半轉與連轉](specs/13-分辨半轉與連轉.md)
14. [顯示紀錄](specs/14-顯示紀錄.md)
15. [記錄拿法](specs/15-記錄拿法.md)
16. [方塊跟著手轉](specs/16-方塊跟著手轉.md)

## 已知限制

- 沒有支援的智慧方塊，就無法產生紀錄，只能看到空白的畫面。
- 階段拆解以 CFOP 解法為準，用其他解法時，分段沒有意義。
- 打亂是隨機步驟，不是比賽用的隨機狀態打亂。
- 執行檔只支援 Windows，目前只在一台 Windows 11 電腦上測試過。

## 授權

[GPLv3](LICENSE)。藍牙協定取自 [cstimer](https://github.com/cs0x7f/cstimer)，陀螺儀資料的格式取自 [smartcube-web-bluetooth](https://github.com/poliva/smartcube-web-bluetooth)，其他用到的套件列在 [THIRD_PARTY.md](THIRD_PARTY.md)。
