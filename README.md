# JG Assistant：用 Telegram 遙控的 AI 個人助理

人在外面，用 Telegram 叫 AI 幫你整理信件、把會議與截止日寫進 Google 日曆、在電腦上執行任務。
**寄信、刪檔、執行指令等高風險動作一律由程式擋下，必須在 Telegram 按 ✅ 才會執行。**

- 不需要另外付 API 費用：使用你既有的 Claude 訂閱（Claude Code 的 `claude -p`）
- 不需要開對外連接埠：Telegram 長輪詢，電腦只主動連出
- 只回應你本人：綁定 Chat ID 白名單

> 📺 影片教學：（YouTube 連結）
> 製作：JG STUDIO

---

## 運作方式

```
Telegram（手機） ⇄ assistant_bot.py（你的電腦）
                     ├─ Chat ID 白名單
                     ├─ 每個任務呼叫一次 claude -p
                     └─ 高風險動作 → 推送 [✅ 執行] [❌ 取消]
工作排程器 07:45 / 18:00 → mail_digest.py → Gmail 摘要 → 寫入 Google 日曆 → 推送 Telegram
```

| 分級 | 工具 | 行為 |
|---|---|---|
| 免授權 | 讀信、搜尋信件、建立草稿、查日曆、新增行程、讀檔、上網查詢 | 直接執行 |
| 需授權 | 寄信、回信、轉寄、刪信、修改/刪除行程、Bash、建立/修改檔案 | 預設封鎖；按 ✅ 後另起一輪、**只開放該工具** |

權限是在 `claude -p` 的 `--allowedTools` / `--disallowedTools` 層級強制執行，不只靠提示詞。
就算有人寄來夾帶指令的郵件，Claude 也沒有權限照做。

---

## 安裝步驟（Windows）

### 0. 準備

- Windows 10 1809 以上
- **Claude Pro 以上方案**（免費方案不含 Claude Code）
- [Python 3.9+](https://www.python.org/downloads/)（安裝時勾選 *Add python.exe to PATH*）
- Telegram 帳號

### 1. 安裝 Claude Code

官方文件：<https://code.claude.com/docs/en/setup>

開啟 **PowerShell**，貼上：

```powershell
irm https://claude.ai/install.ps1 | iex
```

關掉、重開一個 PowerShell，確認安裝成功並登入：

```powershell
claude --version
claude
```

第一次執行 `claude` 會開瀏覽器讓你登入 Claude 帳號。登入完成後輸入 `/exit` 離開。

### 2. 連接 Gmail 與 Google 日曆

1. 到 <https://claude.ai> → 左下角頭像 → **設定 → 連接器（Connectors）**
2. 加入 **Gmail** 與 **Google Calendar**，依畫面授權
3. 回到 PowerShell 確認：

```powershell
claude mcp list
```

看到 `claude.ai Gmail ... ✔ Connected` 與 `claude.ai Google Calendar ... ✔ Connected` 即可。

### 3. 建立 Telegram Bot

1. 在 Telegram 搜尋 **@BotFather**（認明藍勾勾）
2. 傳 `/newbot`，依序輸入顯示名稱、帳號名稱（必須以 `bot` 結尾）
3. 複製它給你的 **Token**（格式：`數字:一串英數字`）

> ⚠️ Token 等於密碼。不要截圖、不要貼到任何地方。外洩時對 @BotFather 傳 `/revoke` 換新的。

### 4. 下載並設定本專案

```powershell
git clone https://github.com/jgstudio-tw/jg-assistant.git C:\jg-assistant
cd C:\jg-assistant
copy .env.example .env
notepad .env
```

把 Token 貼在 `TELEGRAM_BOT_TOKEN=` 後面，存檔。

接著**用手機對你的 bot 傳 `/start`**，然後執行：

```powershell
python setup_chat_id.py
```

它會自動抓出你的 Chat ID 寫入 `.env`，之後 bot 只回應你。

### 5. 啟動與測試

```powershell
python assistant_bot.py
```

手機會收到「🟢 JG 助理已上線」。試試看：

| 指令 | 作用 |
|---|---|
| `/today` | 今日行程與待辦 |
| `/week` | 本週行程 |
| `/digest` | 立即彙整郵件並寫入日曆 |
| `/pending` | 待授權動作 |
| `/new` | 開新對話 |
| `/stop` | 中止目前任務 |
| 直接打字 | 自然語言交辦，30 分鐘內延續同一段對話 |

測試授權流程：傳「用 Bash 執行 echo hello」，應該會跳出 ✅ / ❌ 按鈕。

### 6. 開機自動執行

確認一切正常後，按 `Ctrl+C` 停掉 bot，執行：

```powershell
powershell -ExecutionPolicy Bypass -File .\register_tasks.ps1
```

之後每次登入 Windows，bot 會自動上線；每天 07:45、18:00 自動彙整郵件。

---

## 自訂

- **助理名稱**：改 `core.py` 開頭的 `ASSISTANT_NAME`、`ASSISTANT_NAME_ZH`（檔案裡有 ✏️ 標記）
- **個性、稱呼與規則**：編輯 `CLAUDE.md` 開頭的「角色」段落（例如稱呼、語氣、行事曆寫入規則）
- **排程名稱**：改 `register_tasks.ps1` 的 `$name`
- **彙整時間**：編輯 `register_tasks.ps1` 的 `07:45`、`18:00`，重新執行一次
- **可用工具**：`core.py` 的 `SAFE`（免授權）與 `APPROVABLE`（需授權）

## 注意事項

- 電腦關機或睡眠時 bot 收不到訊息
- 每個任務都會使用你的 Claude 訂閱額度，與你平常使用 Claude Code 共用
- Telegram 一般對話不是端對端加密，請勿透過它傳送密碼或金鑰
- `.env` 已列在 `.gitignore`，請勿把它上傳到任何地方

## 授權與聲明

MIT License。

本專案為 JG STUDIO 的個人作品，與 Anthropic、Telegram、Google 均無任何關聯，亦未獲其背書。「Claude」、「Telegram」、「Gmail」、「Google Calendar」為各該公司的商標，僅用於說明相容性。
