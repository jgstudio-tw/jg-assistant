"""先對你的 bot 傳 /start，再執行本檔：自動讀出你的 Chat ID 並寫入 .env（只接受私人對話、且必須唯一）。"""
import json
import urllib.request
from pathlib import Path

env_path = Path(__file__).resolve().parent / ".env"
lines = env_path.read_text(encoding="utf-8").splitlines()
env = dict(l.split("=", 1) for l in lines if "=" in l and not l.lstrip().startswith("#"))
token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
if ":" not in token:
    raise SystemExit("TELEGRAM_BOT_TOKEN 格式不對：應該是「數字:英數字」，請重新從 @BotFather 複製。")

url = "https://api.telegram.org/bot%s/" % token
me = json.load(urllib.request.urlopen(url + "getMe", timeout=20))["result"]["username"]
updates = json.load(urllib.request.urlopen(url + "getUpdates", timeout=20))["result"]
chats = {u["message"]["chat"]["id"] for u in updates
         if "message" in u and u["message"]["chat"]["type"] == "private"}
if len(chats) != 1:
    raise SystemExit("找到 %d 個私人對話。請只用你自己的帳號對 @%s 傳 /start 後再執行。" % (len(chats), me))

chat_id = chats.pop()
out = [("TELEGRAM_CHAT_ID=%d" % chat_id) if l.startswith("TELEGRAM_CHAT_ID=") else l for l in lines]
env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
print("完成：@%s 只會回應你的帳號。" % me)
