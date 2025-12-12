# bot.py
# TamTam Protection Bot (Webhook + Flask)

import os, re, time, threading
from collections import defaultdict, deque
from flask import Flask, request, jsonify
import requests

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "https://tamtam-protect.onrender.com/")
API_BASE = "https://botapi.tamtam.chat"

MAX_LINKS_WITHIN_SECONDS = 3
WINDOW_SECONDS = 30
BANNED_WORDS = {"spamword1", "badword"}
DELETE_WARN_MESSAGE = "⚠️ تم حذف رسالتك لاحتوائها على محتوى محظور."

user_links = defaultdict(lambda: deque())
app = Flask(__name__)
URL_RE = re.compile(r"https?://|www\.")

def contains_link(t):
    return bool(t and URL_RE.search(t))

def contains_banned_word(t):
    if not t: return False
    t=t.lower()
    return any(w in t for w in BANNED_WORDS)

def delete_message(mid):
    try:
        r=requests.delete(f"{API_BASE}/messages",
                          params={"message_id": mid,"access_token":BOT_TOKEN},timeout=10)
        return r.status_code, r.text
    except Exception as e:
        return None,str(e)

def ban_user(chat_id,user_id,secs=0):
    body={"user_id":user_id}
    if secs>0: body["banned_until_date"]=int(time.time())+secs
    try:
        r=requests.post(f"{API_BASE}/chats/{chat_id}/ban",
                        params={"access_token":BOT_TOKEN},json=body,timeout=10)
        return r.status_code,r.text
    except Exception as e:
        return None,str(e)

def send_message(chat_id,text):
    body={"peer":{"chat_id":chat_id},"message":text}
    try:
        r=requests.post(f"{API_BASE}/messages",
                        params={"access_token":BOT_TOKEN},json=body,timeout=10)
        return r.status_code,r.text
    except Exception as e:
        return None,str(e)

@app.route("/webhook",methods=["POST"])
def webhook():
    u=request.get_json(force=True)
    up=u.get("update") or u
    if up.get("type")=="message_created":
        msg=up.get("payload",{}).get("message",{})
        handle_message(msg)
    return jsonify(ok=True)

def handle_message(msg):
    if not msg: return
    mid=msg.get("mid") or msg.get("id")
    text=msg.get("body","")
    sender=msg.get("sender",{})
    user_id=sender.get("user_id")
    chat=msg.get("chat",{}) or msg.get("peer",{})
    chat_id=chat.get("chat_id")

    if contains_link(text) or contains_banned_word(text):
        delete_message(mid)
        send_message(chat_id,DELETE_WARN_MESSAGE)
        if contains_link(text) and user_id:
            dq=user_links[user_id]
            now=time.time()
            dq.append(now)
            while dq and now-dq[0]>WINDOW_SECONDS:
                dq.popleft()
            if len(dq)>=MAX_LINKS_WITHIN_SECONDS:
                ban_user(chat_id,user_id,3600)
                dq.clear()

def set_webhook():
    try:
        requests.post(f"{API_BASE}/subscriptions",
                      params={"access_token":BOT_TOKEN},
                      json={"url":WEBHOOK_URL},timeout=10)
    except: pass

if __name__=="__main__":
    threading.Thread(target=set_webhook,daemon=True).start()
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
