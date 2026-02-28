import requests
from bs4 import BeautifulSoup

SCHEDULE_URL = "https://portal.nau.edu.ua/schedule/group?id=1828"

def main():
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; ScheduleBot/1.0)"
    }
    resp = requests.get(SCHEDULE_URL, headers=headers, timeout=30)

    print("Status code:", resp.status_code)
    print("HTML length:", len(resp.text))
    print("\nHTML preview (first 800 chars):\n")
    print(resp.text[:800])

    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.select_one("table.schedule")
    print("\nFound table.schedule:", bool(table))

    if table:
        rows = table.select("tbody tr")
        print("Rows in schedule table:", len(rows))

        # подивимось, що є в першій клітинці з парою
        if rows:
            first_row = rows[0]
            t = first_row.select_one("th.hour-name .full-name")
            print("First time cell:", t.text.strip() if t else "Not found")

            tds = first_row.select("td")
            print("TD cells in first row:", len(tds))

            if tds:
                print("\nPreview of first day cell HTML:\n")
                print(tds[0].prettify()[:800])

if __name__ == "__main__":
    main()