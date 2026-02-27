import os
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, date, time
from zoneinfo import ZoneInfo

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

SCHEDULE_URL = "https://portal.nau.edu.ua/schedule/group?id=1828"
KYIV_TZ = ZoneInfo("Europe/Kyiv")

WEEK1_START = date(2026, 2, 16)  # перший тиждень

def get_current_week(today: date) -> int:
    weeks_passed = (today - WEEK1_START).days // 7
    return 1 if weeks_passed % 2 == 0 else 2

def send_telegram_message(text: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    r = requests.post(url, json={"chat_id": CHAT_ID, "text": text}, timeout=30)
    print("Telegram status:", r.status_code)

def parse_time_range(time_str: str):
    start_str, end_str = time_str.split("-")
    h1, m1 = map(int, start_str.split(":"))
    h2, m2 = map(int, end_str.split(":"))
    return time(h1, m1), time(h2, m2)

def main():
    now = datetime.now(KYIV_TZ)
    today = now.date()
    weekday = today.weekday()  # 0 = понеділок
    current_week = get_current_week(today)

    print("Now (Kyiv):", now)
    print("Weekday:", weekday)
    print("Current week:", current_week)

    resp = requests.get(SCHEDULE_URL, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.select_one("table.schedule")
    if not table:
        print("❌ Schedule table not found")
        return

    rows = table.select("tbody tr")
    lessons = []

    for row in rows:
        time_cell = row.select_one("th.hour-name .full-name")
        if not time_cell:
            continue

        time_range = time_cell.text.strip()  # 08:00-09:35
        start_t, _ = parse_time_range(time_range)

        day_cells = row.select("td")
        if weekday >= len(day_cells):
            continue

        cell = day_cells[weekday]

        # 👇 ширші селектори, щоб не ламалось при зміні верстки
        pairs = cell.select("div.pair")

        for pair in pairs:
            subject_el = pair.select_one("div.subject")
            type_el = pair.select_one("div.activity-tag")
            room_el = pair.select_one("div.room span")

            subject = subject_el.text.strip() if subject_el else "Предмет"
            activity = type_el.text.strip() if type_el else "Заняття"
            room = room_el.text.strip() if room_el else "—"

            text_block = pair.get_text(" ", strip=True)
            if "Тиждень 1" in text_block and current_week != 1:
                continue
            if "Тиждень 2" in text_block and current_week != 2:
                continue

            lesson_start_dt = datetime.combine(today, start_t, tzinfo=KYIV_TZ)

            lessons.append({
                "subject": subject,
                "activity": activity,
                "room": room,
                "start": lesson_start_dt,
                "time_range": time_range,
            })

    print("Lessons found:", lessons)

    sent_any = False

    for lesson in lessons:
        notify_time = lesson["start"] - timedelta(minutes=10)

        # ширше вікно, щоб не пропускало запуск GitHub Actions
        if notify_time <= now <= lesson["start"] + timedelta(minutes=5):
            msg = (
                f"⏰ Скоро пара!\n\n"
                f"📚 {lesson['subject']}\n"
                f"🧪 Тип: {lesson['activity']}\n"
                f"🏫 Аудиторія: {lesson['room']}\n"
                f"🕘 Час: {lesson['time_range']}"
            )
            send_telegram_message(msg)
            sent_any = True
            print("✅ Sent:", msg)

    if not sent_any:
        print("ℹ️ No lessons to notify right now")

if __name__ == "__main__":
    main()