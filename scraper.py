import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime, timezone, timedelta
import os

# =====================================================================
# EASY-TO-EDIT CONFIG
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
    "topic_tags": ["h2", "h3"],
    "subtopic_tags": ["h4", "strong"],
    "content_tags": ["p", "li"],
    "stop_at_headings": [
        "Trending", "Recent Post", "UPSC Prelims Current Affairs FAQs",
        "UPSC Mains Current Affairs FAQs", "Archives by Date", "UPSC Exam 2027"
    ],
    "ignore_phrases": [
        "UPSC Calendar", "Mentorship Program", "Test Series", "UPSC Syllabus",
        "Copied!", "Read more about", "Request a call back", "Want to Enroll",
        "Get all your questions answered"
    ]
}
# =====================================================================

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
IST = timezone(timedelta(hours=5, minutes=30))
MONTH_PATTERN = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}", re.I)

def scrape_section(section_cfg):
    res = requests.get(section_cfg["archive_url"], headers=HEADERS, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")
    
    article_url, date_str = None, None
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        # Strictly match a real Date link (e.g., "December 22, 2026") and skip "/page/" links
        if section_cfg["url_slug"] in a["href"] and "/page/" not in a["href"]:
            match = MONTH_PATTERN.search(text)
            if match:
                article_url = a["href"]
                date_str = match.group(0)
                break

    if not article_url:
        return {"date": None, "source_url": section_cfg["archive_url"], "topics": []}

    art_res = requests.get(article_url, headers=HEADERS, timeout=15)
    art_soup = BeautifulSoup(art_res.text, "html.parser")
    for noise in art_soup(["nav", "footer", "header", "script", "style", "aside"]):
        noise.decompose()

    # Focus on main article container if present
    main_container = art_soup.find("article") or art_soup.find("main") or art_soup

    topics = []
    current_topic = None
    all_tags = CONFIG["topic_tags"] + CONFIG["subtopic_tags"] + CONFIG["content_tags"]

    for tag in main_container.find_all(all_tags):
        text = tag.get_text(" ", strip=True)
        if not text:
            continue

        # Stop immediately if we hit footer/sidebar sections
        if any(stop.lower() in text.lower() for stop in CONFIG["stop_at_headings"]):
            break

        if any(p in text for p in CONFIG["ignore_phrases"]):
            continue

        if tag.name in CONFIG["topic_tags"]:
            # Skip the main page title header
            if "Current Affairs" in text and "202" in text:
                continue
            if current_topic and current_topic["items"]:
                topics.append(current_topic)
            current_topic = {"topic": text, "items": []}

        elif current_topic:
            if tag.name in CONFIG["subtopic_tags"] and len(text) < 100:
                if not current_topic["items"] or current_topic["items"][-1]["text"] != text:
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

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"Scraped Prelims ({len(output['prelims']['topics'])} topics) and Mains ({len(output['mains']['topics'])} topics).")

if __name__ == "__main__":
    main()
