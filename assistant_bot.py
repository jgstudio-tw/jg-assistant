"""JG Assistant Telegram bot：長輪詢、只回應本人、一次一個任務、授權按鈕。
助理名稱請改 core.py 的 ASSISTANT_NAME / ASSISTANT_NAME_ZH。"""
import queue
import socket
import sys
import threading
import time
import traceback

import core
from core import ASSISTANT_NAME, ASSISTANT_NAME_ZH, CHAT_ID, deliver, execute_action, list_pending, log, reject_action, run_claude, send, tg

HELP = ASSISTANT_NAME_ZH + """在線。
直接打字交辦任務即可（30 分鐘內延續同一段對話）。
/digest 立即彙整郵件
/today 今日行程與待辦
/week 本週行程
/pending 待授權動作
/new 開新對話
/stop 中止目前任務
/status 狀態"""

SESSION_TTL = 1800
jobs = queue.Queue()
state = {"session": None, "last": 0, "busy": None}


def worker():
    while True:
        name, fn = jobs.get()
        state["busy"] = name
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            log.error("job %s failed: %s", name, traceback.format_exc())
            send("⚠️ %s 失敗：%s" % (name, e))
        finally:
            state["busy"] = None


def chat(text):
    resume = state["session"] if time.time() - state["last"] < SESSION_TTL else None
    reply, sid = run_claude(text, resume=resume)
    if sid:
        state["session"], state["last"] = sid, time.time()
    deliver(reply)


def enqueue(name, fn):
    if state["busy"] or not jobs.empty():
        send("已排入佇列（目前執行：%s）。" % (state["busy"] or "—"))
    jobs.put((name, fn))


def handle_message(msg):
    text = (msg.get("text") or "").strip()
    if not text:
        send("目前只支援文字訊息。")
        return
    cmd = text.split()[0].split("@")[0].lower()
    if cmd in ("/start", "/help"):
        send(HELP)
    elif cmd == "/new":
        state["session"] = None
        send("已開新對話。")
    elif cmd == "/stop":
        send("已中止目前任務。" if core.stop_current() else "目前沒有執行中的任務。")
    elif cmd == "/status":
        send("執行中：%s｜佇列：%d｜待授權：%d" % (state["busy"] or "無", jobs.qsize(), len(list_pending())))
    elif cmd == "/pending":
        rows = list_pending()
        if not rows:
            send("沒有待授權動作。")
        for aid, summary in rows:
            send("🔐 #%d %s" % (aid, summary), buttons=[[("✅ 執行", "ok:%d" % aid), ("❌ 取消", "no:%d" % aid)]])
    elif cmd == "/digest":
        import mail_digest
        enqueue("郵件彙整", mail_digest.run)
    elif cmd == "/today":
        enqueue("今日行程", lambda: chat("列出今天的行程（Google Calendar）與近期截止的待辦，精簡回報。"))
    elif cmd == "/week":
        enqueue("本週行程", lambda: chat("列出從今天起 7 天內的行程與截止日，依日期分組，精簡回報。"))
    else:
        enqueue("對話任務", lambda: chat(text))


def handle_callback(cb):
    tg("answerCallbackQuery", callback_query_id=cb["id"])
    data = cb.get("data", "")
    msg = cb.get("message") or {}
    try:
        tg("editMessageReplyMarkup", chat_id=CHAT_ID, message_id=msg.get("message_id"),
           reply_markup={"inline_keyboard": []})
    except Exception:  # noqa: BLE001
        pass
    kind, _, aid = data.partition(":")
    if not aid.isdigit():
        return
    aid = int(aid)
    if kind == "ok":
        send("收到，執行 #%d。" % aid)
        enqueue("授權動作 #%d" % aid, lambda: send(execute_action(aid)))
    elif kind == "no":
        reject_action(aid)
        send("#%d 已取消。" % aid)


def is_owner(update):
    src = update.get("message") or update.get("callback_query") or {}
    sender = (src.get("from") or {}).get("id")
    chat = ((src.get("message") or src).get("chat") or {}).get("id")
    return sender == CHAT_ID and chat == CHAT_ID


def main():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 47831))  # single instance
    except OSError:
        sys.exit(ASSISTANT_NAME + " already running")
    threading.Thread(target=worker, daemon=True).start()
    tg("setMyCommands", commands=[{"command": c, "description": d} for c, d in [
        ("digest", "立即彙整郵件"), ("today", "今日行程"), ("week", "本週行程"), ("pending", "待授權動作"),
        ("new", "開新對話"), ("stop", "中止任務"), ("status", "狀態")]])
    send("🟢 %s已上線。" % ASSISTANT_NAME_ZH)
    log.info("bot started")
    offset = None
    while True:
        try:
            params = {"timeout": 50, "allowed_updates": ["message", "callback_query"]}
            if offset:
                params["offset"] = offset
            for upd in tg("getUpdates", http_timeout=60, **params):
                offset = upd["update_id"] + 1
                if not is_owner(upd):
                    log.warning("rejected update from non-owner: %s", upd.get("update_id"))
                    continue
                if "callback_query" in upd:
                    handle_callback(upd["callback_query"])
                elif "message" in upd:
                    handle_message(upd["message"])
        except Exception:  # noqa: BLE001
            log.error("poll error: %s", traceback.format_exc(limit=1))
            time.sleep(5)


if __name__ == "__main__":
    main()
