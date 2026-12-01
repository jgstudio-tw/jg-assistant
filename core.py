"""JG Assistant 核心：Telegram API、claude -p 工具分級、待授權動作。"""
import json
import logging
import re
import shutil
import sqlite3
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# =====================================================================
# ✏️ 改名稱看這裡：助理的名字（Telegram 訊息、/help 說明都會跟著改）
ASSISTANT_NAME = "JG Assistant"   # 英文名
ASSISTANT_NAME_ZH = "JG 助理"      # 中文名
# ✏️ 人設、語氣、對你的稱呼：請改 CLAUDE.md 開頭的「角色」段落
# =====================================================================
(ROOT / "logs").mkdir(exist_ok=True)
logging.basicConfig(filename=ROOT / "logs" / "assistant.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
log = logging.getLogger("assistant")


def _load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip("\"'")
    return env


_ENV = _load_env()
CHAT_ID = int(_ENV["TELEGRAM_CHAT_ID"])
_API = "https://api.telegram.org/bot%s/" % _ENV["TELEGRAM_BOT_TOKEN"]
del _ENV

# ---------------------------------------------------------------- Telegram
def tg(method, http_timeout=30, **params):
    req = urllib.request.Request(_API + method, data=json.dumps(params).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=http_timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError("telegram %s failed: %s" % (method, data.get("description")))
    return data["result"]


def send(text, buttons=None):
    """Send plain text to the owner; buttons = [[(label, callback_data), ...], ...]."""
    text = text.strip() or "（無內容）"
    chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)]
    for i, chunk in enumerate(chunks):
        params = {"chat_id": CHAT_ID, "text": chunk, "disable_web_page_preview": True}
        if buttons and i == len(chunks) - 1:
            params["reply_markup"] = {"inline_keyboard": [
                [{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
        tg("sendMessage", **params)


# ---------------------------------------------------------------- Tool tiers
G, C = "mcp__claude_ai_Gmail__", "mcp__claude_ai_Google_Calendar__"
SAFE = ([G + x for x in "search_threads get_thread get_message list_labels list_drafts get_draft create_draft".split()]
        + [C + x for x in "list_calendars list_events search_events get_event suggest_time create_event".split()]
        + ["Read", "Glob", "Grep", "WebSearch", "WebFetch"])
APPROVABLE = set(
    [G + x for x in ("send_message reply forward trash_message trash_thread update_draft delete_draft "
                     "label_message label_thread update_message_labels").split()]
    + [C + x for x in "update_event delete_event respond_to_event create_event".split()]
    + ["Bash", "Write", "Edit"])
ALWAYS_DENY = [G + x for x in ("delete_label mark_message_spam mark_thread_spam apply_sensitive_message_label "
                               "apply_sensitive_thread_label").split()]

CLAUDE = shutil.which("claude") or "claude"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
current_proc = None  # for /stop


def run_claude(prompt, extra_tools=(), resume=None, timeout=900):
    """Run `claude -p` in ROOT. Returns (text, session_id). Unlisted tools are denied in -p mode."""
    global current_proc
    extra = [t for t in extra_tools if t in APPROVABLE]
    allowed = SAFE + [t for t in extra if t not in SAFE]
    denied = sorted((APPROVABLE - set(allowed)) | set(ALWAYS_DENY))
    cmd = [CLAUDE, "-p", "--output-format", "json",
           "--allowedTools", ",".join(allowed), "--disallowedTools", ",".join(denied)]
    if resume:
        cmd += ["--resume", resume]
    log.info("claude run extra=%s resume=%s", extra, bool(resume))
    current_proc = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                    creationflags=NO_WINDOW)
    try:
        out, err = current_proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        current_proc.kill()
        return "任務逾時（%d 分鐘），已中止。" % (timeout // 60), None
    finally:
        rc, current_proc = current_proc.returncode, None
    try:
        data = json.loads(out)
        return data.get("result") or "（無輸出）", data.get("session_id")
    except ValueError:
        log.error("claude rc=%s err=%s", rc, (err or "")[-500:])
        return "執行失敗或已被中止。", None


def stop_current():
    if current_proc and current_proc.poll() is None:
        current_proc.kill()
        return True
    return False


# ---------------------------------------------------------------- Pending actions
_DB = ROOT / "assistant.db"
_ACTION_RE = re.compile(r"```assistant-action\s*(\{.*?\})\s*```", re.S)


def db():
    con = sqlite3.connect(str(_DB))
    con.execute("""CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, created REAL, summary TEXT,
                   tools TEXT, instructions TEXT, status TEXT DEFAULT 'pending')""")
    return con


def deliver(text):
    """Send Claude's reply; turn each assistant-action block into an approval request."""
    actions = []
    for m in _ACTION_RE.finditer(text):
        try:
            a = json.loads(m.group(1))
            tools = [t for t in a.get("tools", []) if t in APPROVABLE]
            if tools and a.get("instructions"):
                actions.append((a.get("summary", "未命名動作"), tools, a["instructions"]))
        except ValueError:
            log.warning("bad action block")
    body = _ACTION_RE.sub("", text).strip()
    if body:
        send(body)
    with db() as con:
        for summary, tools, instr in actions:
            aid = con.execute("INSERT INTO actions(created,summary,tools,instructions) VALUES(?,?,?,?)",
                              (time.time(), summary, json.dumps(tools), instr)).lastrowid
            send("🔐 需要授權 #%d\n%s\n\n細節：\n%s" % (aid, summary, instr[:1500]),
                 buttons=[[("✅ 執行", "ok:%d" % aid), ("❌ 取消", "no:%d" % aid)]])


def execute_action(aid):
    with db() as con:
        row = con.execute("SELECT summary,tools,instructions,status,created FROM actions WHERE id=?",
                          (aid,)).fetchone()
        if not row or row[3] != "pending":
            return "#%d 不存在或已處理。" % aid
        if time.time() - row[4] > 86400:
            con.execute("UPDATE actions SET status='expired' WHERE id=?", (aid,))
            return "#%d 已超過 24 小時失效，請重新下指令。" % aid
        con.execute("UPDATE actions SET status='approved' WHERE id=?", (aid,))
    prompt = ("使用者已核准以下動作（#%d），請精確執行，不得做任何額外變更，也不得再輸出 assistant-action。"
              "完成後用 3 行內回報結果。\n動作：%s\n步驟：%s" % (aid, row[0], row[2]))
    text, _ = run_claude(prompt, extra_tools=json.loads(row[1]))
    with db() as con:
        con.execute("UPDATE actions SET status='done' WHERE id=?", (aid,))
    return _ACTION_RE.sub("", text).strip()


def reject_action(aid):
    with db() as con:
        con.execute("UPDATE actions SET status='rejected' WHERE id=? AND status='pending'", (aid,))


def list_pending():
    with db() as con:
        return con.execute("SELECT id,summary FROM actions WHERE status='pending' AND created>?",
                           (time.time() - 86400,)).fetchall()
