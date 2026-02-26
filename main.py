import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, date
import os
import json
from pathlib import Path

URL = "https://portal.nau.edu.ua/schedule/group?id=1828"

BOT_TOKEN = os.environ["8774872096:AAHd7gboMGuyNkC-v2u1QcpyUzYm9aEGhGc"]
CHAT_ID = os.environ["626496937"]

STATE_FILE = Path("sent.json")

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=20)

# ====== ЛОГІКА ЧЕРГУВАННЯ ТИЖНІВ (1/2) ======
WEEK1_START = date(2026, 2, 16)  # перший день 1-го тижня
today_d = date.today()
days_passed = max(0, (today_d - WEEK1_START).days)
week_index = (days_passed // 7) % 2
WEEK_TYPE = 1 if week_index == 0 else 2  # 1 або 2

# ====== СТАН (щоб не дублювати повідомлення) ======
if STATE_FILE.exists():
    sent = json.loads(STATE_FILE.read_text(encoding="utf-8"))
else:
    sent = []

# ====== ЗАВАНТАЖУЄМО СТОРІНКУ ======
html = requests.get(URL, timeout=30).text
soup = BeautifulSoup(html, "html.parser")

now = datetime.now()
soon = now + timedelta(minutes=10)
today_weekday = now.weekday()  # 0=пн ... 6=нд

day_map = {
    "Понеділок": 0,
    "Вівторок": 1,
    "Середа": 2,
    "Четвер": 3,
    "Пʼятниця": 4,
    "Субота": 5,
    "Неділя": 6,
}

# ====== ВИЗНАЧАЄМО, ЯКИЙ ТИЖДЕНЬ ЗАРАЗ ПОКАЗАНИЙ НА СТОРІНЦІ ======
week_title = soup.select_one("h2")
page_week = 1 if week_title and "1" in week_title.text else 2

# Якщо сторінка показує не той тиждень — просто виходимо (без спаму)
if page_week != WEEK_TYPE:
    print("На сторінці зараз інший тиждень, чекаю потрібний.")
    raise SystemExit(0)

table = soup.select_one("table.schedule")
if not table:
    print("Не знайшов таблицю розкладу.")
    raise SystemExit(0)

header_days = [th.text.strip() for th in table.select("th.day-name")]

for row in table.select("tbody tr"):
    time_el = row.select_one("th .full-name")
    if not time_el:
        continue

    time_text = time_el.text.strip()  # 08:00-09:35

    for idx, cell in enumerate(row.select("td")):
        if idx >= len(header_days):
            continue

        day_name = header_days[idx]
        if day_map.get(day_name) != today_weekday:
            continue

        for pair in cell.select(".pair"):
            subject_el = pair.select_one(".subject")
            if not subject_el:
                continue

            subject = subject_el.text.strip()
            lesson_type = pair.select_one(".activity-tag")
            lesson_type = lesson_type.text.strip() if lesson_type else "Заняття"
            room_el = pair.select_one(".room span")
            room = room_el.text.strip() if room_el else "—"

            try:
                start_str = time_text.split("-")[0]
                start_time = datetime.strptime(start_str, "%H:%M").replace(
                    year=now.year, month=now.month, day=now.day
                )
            except:
                continue

            key = f"{today_d}|{time_text}|{subject}"

            if now <= start_time <= soon and key not in sent:
                msg = (
                    f"⏰ Через 10 хв\n"
                    f"📚 {subject} ({lesson_type})\n"
                    f"🏫 {room}\n"
                    f"🕘 {time_text}"
                )
                send_message(msg)
                sent.append(key)

STATE_FILE.write_text(json.dumps(sent, ensure_ascii=False), encoding="utf-8")