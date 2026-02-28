import os
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, date, time
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

SCHEDULE_URL = "https://portal.nau.edu.ua/schedule/group?id=1828"
KYIV_TZ = ZoneInfo("Europe/Kyiv")

WEEK1_START = date(2026, 2, 16)

def get_current_week(today: date) -> int:
    weeks_passed = (today - WEEK1_START).days // 7
    return 1 if weeks_passed % 2 == 0 else 2

def send_telegram_message(text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=30)

def get_updates(offset=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    params = {"timeout": 10}
    if offset:
        params["offset"] = offset
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()["result"]

def parse_time_range(time_str: str):
    start_str, end_str = time_str.split("-")
    h1, m1 = map(int, start_str.split(":"))
    h2, m2 = map(int, end_str.split(":"))
    return time(h1, m1), time(h2, m2)

def fetch_week_schedule(for_date: date):
    weekday = for_date.weekday()
    current_week = get_current_week(for_date)

    headers = {"User-Agent": "Mozilla/5.0 (compatible; ScheduleBot/1.0)"}
    resp = requests.get(SCHEDULE_URL, headers=headers, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.select_one("table.schedule")
    if not table:
        return {}

    rows = table.select("tbody tr")
    week_data = {i: [] for i in range(5)}  # 0-4: пн-пт

    for row in rows:
        time_cell = row.select_one("th.hour-name .full-name")
        if not time_cell:
            continue

        time_range = time_cell.text.strip()
        start_t, _ = parse_time_range(time_range)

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

def handle_commands():
    updates = get_updates()
    if not updates:
        return

    last_update_id = updates[-1]["update_id"]
    for upd in updates:
        msg = upd.get("message", {})
        text = msg.get("text", "")
        chat_id = msg.get("chat", {}).get("id")

        if chat_id and text == "/week":
            today = datetime.now(KYIV_TZ).date()
            current_week = get_current_week(today)
            week_data = fetch_week_schedule(today)
            msg_text = format_week_message(week_data, current_week)
            send_telegram_message(msg_text)

        if chat_id and text == "/today":
            today = datetime.now(KYIV_TZ).date()
            current_week = get_current_week(today)
            week_data = fetch_week_schedule(today)
            lessons = week_data.get(today.weekday(), [])
            if not lessons:
                send_telegram_message("📅 Сьогодні пар немає 🎉")
            else:
                lines = [f"📅 Пари на сьогодні (тиждень {current_week}):\n"]
                for l in lessons:
                    lines.append(
                        f"⏰ {l['time_range']} | {l['subject']} ({l['activity']}), ауд. {l['room']}"
                    )
                send_telegram_message("\n".join(lines))

    # відмічаємо апдейти як прочитані
    get_updates(offset=last_update_id + 1)

def notify_before_lessons():
    now = datetime.now(KYIV_TZ)
    today = now.date()
    weekday = today.weekday()
    current_week = get_current_week(today)

    headers = {"User-Agent": "Mozilla/5.0 (compatible; ScheduleBot/1.0)"}
    resp = requests.get(SCHEDULE_URL, headers=headers, timeout=30)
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
                send_telegram_message(msg)

def main():
    handle_commands()
    notify_before_lessons()

if __name__ == "__main__":
    main()