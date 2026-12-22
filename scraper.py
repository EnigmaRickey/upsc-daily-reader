import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime, timezone, timedelta
import os

DOMAIN = "https://vajiramandravi.com"

# =====================================================================
# EASY-TO-EDIT CONFIG
# =====================================================================
CONFIG = {
    "sections": [
        {
            "key": "prelims",
            "path": "/current-affairs/upsc-prelims-current-affairs/",
            "url_slug": "/upsc-prelims-current-affairs/"
        },
        {
            "key": "mains",
            "path": "/current-affairs/upsc-mains-current-affairs/",
            "url_slug": "/upsc-mains-current-affairs/"
        }
    ],
    "topic_tags": ["h2"],                     # Main topic card title
    "subtopic_tags": ["h3", "h4", "h5"],      # Subheadings inside each card
    "content_tags": ["p", "li"],              # Paragraphs and bullet points
    "skip_faq_sections": True,                # Skips repetitive "... FAQs" & Q1/Q2 blocks
    "ignore_headings": [
        "Trending", "Recent Post", "Archives by Date", "Related Posts",
        "UPSC Exam 2027", "Table of Contents", "Leave a Reply",
        "UPSC Prelims Current Affairs FAQs", "UPSC Mains Current Affairs FAQs"
    ],
    "ignore_phrases": [
        "UPSC Calendar", "Mentorship Program", "Test Series", "UPSC Syllabus",
        "Copied!", "Read more about", "Request a call back", "Want to Enroll",
        "Get all your questions answered", "tailored for aspirants",
        "Vajiram & Ravi provides Daily", "UPSC Prelims Result", "UPSC Mains Result"
    ]
}
# =====================================================================

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
IST = timezone(timedelta(hours=5, minutes=30))
MONTH_PATTERN = re.compile(
    r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}",
    re.I
)
NEWS_SOURCE_PATTERN = re.compile(r"^News\s*:\s*", re.I)
FAQ_Q_PATTERN = re.compile(r"^Q\d+\s*[:\.]", re.I)

def find_latest_url(section_cfg):
    archive_url = DOMAIN + section_cfg["path"]
    res = requests.get(archive_url, headers=HEADERS, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")

    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(" ", strip=True)
        if section_cfg["url_slug"] in href and "/page/" not in href:
            match = MONTH_PATTERN.search(text)
            if match:
                full_url = href if href.startswith("http") else DOMAIN + href
                return full_url, match.group(0)

    now_ist = datetime.now(IST)
    for days_ago in [0, 1, 2]:
        dt = now_ist - timedelta(days=days_ago)
        test_url = f"{archive_url}{dt.year}/{dt.month:02d}/{dt.day:02d}/"
        test_res = requests.get(test_url, headers=HEADERS, timeout=15)
        if test_res.status_code == 200 and "Current Affairs for" in test_res.text:
            return test_url, dt.strftime("%B %d, %Y")

    return None, None

def scrape_section(section_cfg):
    article_url, date_str = find_latest_url(section_cfg)
    if not article_url:
        return {"date": None, "source_url": DOMAIN + section_cfg["path"], "topics": []}

    art_res = requests.get(article_url, headers=HEADERS, timeout=15)
    art_soup = BeautifulSoup(art_res.text, "html.parser")

    for noise in art_soup(["nav", "footer", "header", "script", "style", "aside"]):
        noise.decompose()

    root = art_soup.body or art_soup
    topics = []
    current_topic = None
    skip_block = False
    all_tags = CONFIG["topic_tags"] + CONFIG["subtopic_tags"] + CONFIG["content_tags"]

    for tag in root.find_all(all_tags):
        if tag.name == "p" and tag.find_parent("li"):
            continue

        text = tag.get_text(" ", strip=True)
        if not text:
            continue

        if any(phrase in text for phrase in CONFIG["ignore_phrases"]):
            continue

        # 1. MAIN TOPIC HEADINGS (<h2>)
        if tag.name in CONFIG["topic_tags"]:
            # Save previous valid topic
            if current_topic and current_topic["items"]:
                topics.append(current_topic)
                current_topic = None

            lower_text = text.lower()
            is_banner = lower_text.startswith("upsc prelims current affairs") or lower_text.startswith("upsc mains current affairs")
            is_ignored = any(ign.lower() in lower_text for ign in CONFIG["ignore_headings"])
            is_faq = CONFIG["skip_faq_sections"] and lower_text.endswith("faqs")

            if is_banner or is_ignored or is_faq:
                skip_block = True
                continue

            skip_block = False
            current_topic = {"topic": text, "items": []}

        # 2. SUBHEADINGS & CONTENT INSIDE CURRENT TOPIC
        elif current_topic and not skip_block:
            # If we hit a FAQ subheading or "Q1:" inside Mains, skip the rest of that FAQ block
            if CONFIG["skip_faq_sections"] and (text.lower().endswith("faqs") or FAQ_Q_PATTERN.match(text)):
                skip_block = True
                continue

            # Skip Table of Contents anchor links (<li> wrapping only an <a> tag)
            if tag.name == "li":
                a_tag = tag.find("a")
                if a_tag and a_tag.get_text(" ", strip=True) == text:
                    continue

            # Skip standalone date stamps ("December 22, 2026") and "News: TOI/NOA" tags
            if MONTH_PATTERN.fullmatch(text) or NEWS_SOURCE_PATTERN.match(text):
                continue

            if tag.name in CONFIG["subtopic_tags"]:
                if not current_topic["items"] or current_topic["items"][-1]["text"] != text:
                    current_topic["items"].append({"type": "subheading", "text": text})

            elif tag.name in CONFIG["content_tags"] and len(text) > 12:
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
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                old = json.load(f)
            same_p = (
                old.get("prelims", {}).get("date") == output["prelims"]["date"]
                and len(old.get("prelims", {}).get("topics", [])) == len(output["prelims"]["topics"])
                and len(output["prelims"]["topics"]) > 0
            )
            same_m = (
                old.get("mains", {}).get("date") == output["mains"]["date"]
                and len(old.get("mains", {}).get("topics", [])) == len(output["mains"]["topics"])
                and len(output["mains"]["topics"]) > 0
            )
            if same_p and same_m:
                print("Already up to date.")
                return
        except Exception:
            pass

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"Success: Prelims ({len(output['prelims']['topics'])} topics), Mains ({len(output['mains']['topics'])} topics).")

if __name__ == "__main__":
    main()
