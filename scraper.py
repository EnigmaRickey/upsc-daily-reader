import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime, timezone, timedelta
import os

# =====================================================================
# EASY-TO-EDIT CONFIG (Edit here if Vajiram & Ravi changes layout/URLs)
# =====================================================================
CONFIG = {
    "sections": [
        {
            "key": "prelims",
            "label": "Prelims Pointers",
            "archive_url": "https://vajiramandravi.com/current-affairs/upsc-prelims-current-affairs/",
            "url_slug": "/upsc-prelims-current-affairs/"
        },
        {
            "key": "mains",
            "label": "Mains Articles",
            "archive_url": "https://vajiramandravi.com/current-affairs/upsc-mains-current-affairs/",
            "url_slug": "/upsc-mains-current-affairs/"
        }
    ],
    "topic_tags": ["h2"],               # Main topic headings
    "subtopic_tags": ["h3", "h4"],      # Subheadings inside a topic
    "content_tags": ["p", "li"],        # Pointers / paragraphs
    "ignore_phrases": [
        "UPSC Calendar", "Mentorship Program", "Test Series", "UPSC Syllabus",
        "Copied!", "Read more about", "Request a call back", "Recent Post",
        "UPSC Prelims Current Affairs", "UPSC Mains Current Affairs", "UPSC Exam"
    ]
}
# =====================================================================

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
IST = timezone(timedelta(hours=5, minutes=30))

def scrape_section(section_cfg):
    res = requests.get(section_cfg["archive_url"], headers=HEADERS, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")
    
    article_url, date_str = None, None
    for a in soup.find_all("a", href=True):
        if section_cfg["url_slug"] in a["href"] and "→" in a.text:
            article_url = a["href"]
            date_str = a.text.replace("→", "").strip()
            break

    if not article_url:
        return {"date": None, "source_url": section_cfg["archive_url"], "topics": []}

    art_res = requests.get(article_url, headers=HEADERS, timeout=15)
    art_soup = BeautifulSoup(art_res.text, "html.parser")
    for noise in art_soup(["nav", "footer", "header", "script", "style"]):
        noise.decompose()

    topics = []
    current_topic = None
    all_tags = CONFIG["topic_tags"] + CONFIG["subtopic_tags"] + CONFIG["content_tags"]

    for tag in art_soup.find_all(all_tags):
        text = tag.get_text(" ", strip=True)
        if not text or any(p in text for p in CONFIG["ignore_phrases"]):
            continue

        if tag.name in CONFIG["topic_tags"]:
            if current_topic and current_topic["items"]:
                topics.append(current_topic)
            current_topic = {"topic": text, "items": []}
        elif current_topic:
            if tag.name in CONFIG["subtopic_tags"]:
                current_topic["items"].append({"type": "subheading", "text": text})
            elif tag.name in CONFIG["content_tags"] and len(text) > 25:
                if not current_topic["items"] or current_topic["items"][-1]["text"] != text:
                    current_topic["items"].append({"type": "bullet", "text": text})

    if current_topic and current_topic["items"]:
        topics.append(current_topic)

    return {
        "date": date_str,
        "source_url": article_url,
        "topics": topics
    }

def main():
    output = {
        "last_checked_ist": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "prelims": scrape_section(CONFIG["sections"][0]),
        "mains": scrape_section(CONFIG["sections"][1])
    }

    if os.path.exists("data.json"):
        with open("data.json", "r", encoding="utf-8") as f:
            old = json.load(f)
        same_p = old.get("prelims", {}).get("date") == output["prelims"]["date"] and len(old.get("prelims", {}).get("topics", [])) == len(output["prelims"]["topics"])
        same_m = old.get("mains", {}).get("date") == output["mains"]["date"] and len(old.get("mains", {}).get("topics", [])) == len(output["mains"]["topics"])
        if same_p and same_m:
            print("Both Prelims and Mains are already up to date.")
            return

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print("Updated data.json successfully.")

if __name__ == "__main__":
    main()

