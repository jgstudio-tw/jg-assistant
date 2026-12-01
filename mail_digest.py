"""Mail digest: scan new important mail -> write meetings/deadlines to Google Calendar -> push to Telegram.
Run by Task Scheduler (07:45 / 18:00) or the bot's /digest command."""
import json
import time
from datetime import datetime

from core import ROOT, deliver, log, run_claude, send

STATE = ROOT / "digest_state.json"

PROMPT = """執行郵件彙整任務（現在：{now}，台北時間）。

1. 用 Gmail search_threads 查詢：after:{since} (is:unread OR is:important) -category:promotions -category:social -category:forums
   必要時用 get_thread 讀內文。忽略廣告、電子報、系統通知、驗證碼、社群通知。
2. 依 CLAUDE.md 的「行事曆寫入規則」把會議、約定、截止日寫進 Google Calendar 主行事曆（先查重）。
3. 需要使用者回覆或決策的信：先 create_draft 擬好回覆草稿，再為「寄出」輸出 assistant-action 授權請求。
4. 以下格式回報（純文字，精簡）：
📬 郵件彙整 {label}
【重點】每項一行：寄件者｜一句話重點
【待辦】每項一行，附期限
【已寫入行事曆】日期 標題
【可疑】可能的詐騙/釣魚（沒有就省略此段）
若無任何新重要郵件，只回「📬 {label}：無新重要郵件。」
"""


def run():
    since = int(time.time()) - 2 * 86400
    if STATE.exists():
        since = json.loads(STATE.read_text(encoding="utf-8")).get("last", since)
    start = int(time.time())
    now = datetime.now()
    label = "晨報" if now.hour < 12 else "晚報"
    text, _ = run_claude(PROMPT.format(now=now.strftime("%Y-%m-%d %H:%M"), since=since, label=label))
    deliver(text)
    if not text.startswith(("執行失敗", "任務逾時")):
        STATE.write_text(json.dumps({"last": start}), encoding="utf-8")
    log.info("digest done")


if __name__ == "__main__":
    try:
        run()
    except Exception as e:  # noqa: BLE001
        log.exception("digest failed")
        send("⚠️ 郵件彙整失敗：%s" % e)
