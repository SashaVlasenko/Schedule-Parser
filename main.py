import os
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, date, time as dtime
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ.get("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("Set BOT_TOKEN env var")

SCHEDULE_URL = "https://portal.nau.edu.ua/schedule/group?id=1828"
KYIV_TZ = ZoneInfo("Europe/Kyiv")

# Перший тиждень почався 16.02.2026
WEEK1_START = date(2026, 2, 16)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NAU-Schedule-Bot/1.0)"}

def get_current_week(today: date) -> int:
    weeks_passed = (today - WEEK1_START).days // 7
    return 1 if weeks_passed % 2 == 0 else 2

def send_telegram_message_to(chat_id: int, text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    r = requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=30)
    r.raise_for_status()

def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    params = {"timeout": 20}
    if offset is not None:
        params["offset"] = offset
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json().get("result", [])

def parse_time_range(time_str: str):
    start_str, end_str = time_str.split("-")
    h1, m1 = map(int, start_str.split(":"))
    h2, m2 = map(int, end_str.split(":"))
    return dtime(h1, m1), dtime(h2, m2)

def fetch_week_schedule(for_date: date):
    current_week = get_current_week(for_date)

    resp = requests.get(SCHEDULE_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.select_one("table.schedule")
    if not table:
        return {i: [] for i in range(5)}

    rows = table.select("tbody tr")
    week_data = {i: [] for i in range(5)}  # 0-4: пн-пт

    for row in rows:
        time_cell = row.select_one("th.hour-name .full-name")
        if not time_cell:
            continue

        time_range = time_cell.text.strip()
        day_cells = row.select("td")

        for day_idx in range(min(5, len(day_cells))):
            cell = day_cells[day_idx]
            pairs = cell.select(".pairs .pair")

            for pair in pairs:
                subject_el = pair.select_one(".subject")
                type_el = pair.select_one(".activity-tag")
                room_el = pair.select_one(".room span")

                subject = subject_el.text.strip() if subject_el else "Предмет"
                activity = type_el.text.strip() if type_el else "Заняття"
                room = room_el.text.strip() if room_el else "—"

                text_block = pair.get_text(" ", strip=True)
                if "Тиждень 1" in text_block and current_week != 1:
                    continue
                if "Тиждень 2" in text_block and current_week != 2:
                    continue

                week_data[day_idx].append({
                    "time_range": time_range,
                    "subject": subject,
                    "activity": activity,
                    "room": room
                })

    return week_data

def format_week_message(week_data, current_week):
    days = ["Понеділок", "Вівторок", "Середа", "Четвер", "Пʼятниця"]
    lines = [f"📅 Розклад на тиждень (тиждень {current_week})\n"]

    for i, day in enumerate(days):
        lines.append(f"\n🔹 {day}")
        lessons = week_data.get(i, [])
        if not lessons:
            lines.append("  — пар немає")
        else:
            for l in lessons:
                lines.append(
                    f"  ⏰ {l['time_range']} | {l['subject']} ({l['activity']}), ауд. {l['room']}"
                )

    return "\n".join(lines)

def format_today_message(week_data, today_idx, current_week):
    lessons = week_data.get(today_idx, [])
    if not lessons:
        return "📅 Сьогодні пар немає 🎉"

    lines = [f"📅 Пари на сьогодні (тиждень {current_week}):\n"]
    for l in lessons:
        lines.append(
            f"⏰ {l['time_range']} | {l['subject']} ({l['activity']}), ауд. {l['room']}"
        )
    return "\n".join(lines)

_last_update_id = None

def handle_commands():
    global _last_update_id
    updates = get_updates(offset=_last_update_id + 1 if _last_update_id is not None else None)
    if not updates:
        return

    for upd in updates:
        _last_update_id = upd["update_id"]
        msg = upd.get("message", {})
        text = (msg.get("text") or "").strip()
        chat_id = msg.get("chat", {}).get("id")

        if not chat_id:
            continue  # пропускаємо повідомлення без chat_id

        now = datetime.now(KYIV_TZ)
        today = now.date()
        current_week = get_current_week(today)

        if text == "/week":
            week_data = fetch_week_schedule(today)
            send_telegram_message_to(chat_id, format_week_message(week_data, current_week))

        elif text == "/today":
            week_data = fetch_week_schedule(today)
            send_telegram_message_to(chat_id, format_today_message(week_data, today.weekday(), current_week))

        elif text == "/ping":
            send_telegram_message_to(chat_id, "🏓 Pong! Бот онлайн.")

def notify_before_lessons():
    now = datetime.now(KYIV_TZ)
    today = now.date()
    weekday = today.weekday()
    current_week = get_current_week(today)

    resp = requests.get(SCHEDULE_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.select_one("table.schedule")
    if not table:
        return

    rows = table.select("tbody tr")

    for row in rows:
        time_cell = row.select_one("th.hour-name .full-name")
        if not time_cell:
            continue

        time_range = time_cell.text.strip()
        start_t, _ = parse_time_range(time_range)

        day_cells = row.select("td")
        if weekday >= len(day_cells):
            continue

        cell = day_cells[weekday]
        pairs = cell.select(".pairs .pair")

        for pair in pairs:
            subject_el = pair.select_one(".subject")
            type_el = pair.select_one(".activity-tag")
            room_el = pair.select_one(".room span")

            subject = subject_el.text.strip() if subject_el else "Предмет"
            activity = type_el.text.strip() if type_el else "Заняття"
            room = room_el.text.strip() if room_el else "—"

            text_block = pair.get_text(" ", strip=True)
            if "Тиждень 1" in text_block and current_week != 1:
                continue
            if "Тиждень 2" in text_block and current_week != 2:
                continue

            lesson_start_dt = datetime.combine(today, start_t, tzinfo=KYIV_TZ)
            notify_time = lesson_start_dt - timedelta(minutes=10)

            if notify_time <= now <= lesson_start_dt + timedelta(minutes=5):
                msg = (
                    f"⏰ Скоро пара!\n\n"
                    f"📚 {subject}\n"
                    f"🧪 Тип: {activity}\n"
                    f"🏫 Аудиторія: {room}\n"
                    f"🕘 Час: {time_range}"
                )
                # Тут надсилаємо лише собі (можна залишити старий CHAT_ID)
                chat_id = int(os.environ.get("CHAT_ID", 0))
                if chat_id:
                    send_telegram_message_to(chat_id, msg)

def main_loop():
    print("Bot started...")
    while True:
        try:
            handle_commands()
            notify_before_lessons()
        except Exception as e:
            print("Error:", e)
        time.sleep(60)  # раз на хвилину

if __name__ == "__main__":
    main_loop()