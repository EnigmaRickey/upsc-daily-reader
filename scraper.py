import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime, timezone, timedelta
import os

DOMAIN = "https://vajiramandravi.com"

CONFIG = {
    "sections": list((
        dict(
            key="prelims",
            path="/current-affairs/upsc-prelims-current-affairs/",
            url_slug="/upsc-prelims-current-affairs/"
        ),
        dict(
            key="mains",
            path="/current-affairs/upsc-mains-current-affairs/",
            url_slug="/upsc-mains-current-affairs/"
        )
    )),
    "topic_tags": list(("h2",)),
    "subtopic_tags": list(("h3", "h4", "h5")),
    "content_tags": list(("p", "li")),
    "skip_faq_sections": True,
    "ignore_headings": list((
        "Trending", "Recent Post", "Archives by Date", "Related Posts",
        "UPSC Exam 2027", "Table of Contents", "Leave a Reply",
        "UPSC Prelims Current Affairs FAQs", "UPSC Mains Current Affairs FAQs"
    )),
    "ignore_phrases": list((
        "UPSC Calendar", "Mentorship Program", "Test Series", "UPSC Syllabus",
        "Copied!", "Read more about", "Request a call back", "Want to Enroll",
        "Get all your questions answered", "tailored for aspirants",
        "Vajiram & Ravi provides Daily", "UPSC Prelims Result", "UPSC Mains Result"
    ))
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
}
IST = timezone(timedelta(hours=5, minutes=30))
MONTH_PATTERN = re.compile(
    r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}",
    re.I
)
NEWS_SOURCE_PATTERN = re.compile(r"^News\s*:\s*", re.I)
FAQ_Q_PATTERN = re.compile(r"^Q\d+\s*[:\.]", re.I)


def find_latest_url(section_cfg):
    archive_url = DOMAIN + section_cfg.get("path")
    res = requests.get(archive_url, headers=HEADERS, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")

    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        text = a.get_text(" ", strip=True)
        if section_cfg.get("url_slug") in href and "/page/" not in href:
            match = MONTH_PATTERN.search(text)
            if match:
                full_url = href if href.startswith("http") else DOMAIN + href
                return full_url, match.group(0)

    now_ist = datetime.now(IST)
    for days_ago in range(3):
        dt = now_ist - timedelta(days=days_ago)
        test_url = f"{archive_url}{dt.year}/{dt.month:02d}/{dt.day:02d}/"
        test_res = requests.get(test_url, headers=HEADERS, timeout=15)
        if test_res.status_code == 200 and "Current Affairs for" in test_res.text:
            return test_url, dt.strftime("%B %d, %Y")

    return None, None


def scrape_section(section_cfg):
    article_url, date_str = find_latest_url(section_cfg)
    if not article_url:
        return dict(date=None, source_url=DOMAIN + section_cfg.get("path"), topics=list())

    art_res = requests.get(article_url, headers=HEADERS, timeout=15)
    print(f"Fetched {section_cfg.get('key')}: {article_url} (HTTP {art_res.status_code}, {len(art_res.text)} bytes)")
    art_soup = BeautifulSoup(art_res.text, "html.parser")

    for noise in art_soup.find_all(list(("nav", "footer", "script", "style", "aside"))):
        noise.decompose()

    root = art_soup.body or art_soup
    topics = list()
    current_topic = None
    skip_block = False
    all_tags = CONFIG.get("topic_tags") + CONFIG.get("subtopic_tags") + CONFIG.get("content_tags")

    for tag in root.find_all(all_tags):
        if tag.name == "p" and tag.find_parent("li"):
            continue

        text = tag.get_text(" ", strip=True)
        if not text:
            continue

        if any(phrase in text for phrase in CONFIG.get("ignore_phrases")):
            continue

        if tag.name in CONFIG.get("topic_tags"):
            if current_topic and current_topic.get("items"):
                topics.append(current_topic)
                current_topic = None

            lower_text = text.lower()
            is_banner = lower_text.startswith("upsc prelims current affairs") or lower_text.startswith("upsc mains current affairs")
            is_ignored = any(ign.lower() in lower_text for ign in CONFIG.get("ignore_headings"))
            is_faq = CONFIG.get("skip_faq_sections") and lower_text.endswith("faqs")

            if is_banner or is_ignored or is_faq:
                skip_block = True
                continue

            skip_block = False
            current_topic = dict(topic=text, items=list())

        elif current_topic and not skip_block:
            if CONFIG.get("skip_faq_sections") and (text.lower().endswith("faqs") or FAQ_Q_PATTERN.match(text)):
                skip_block = True
                continue

            if tag.name == "li":
                a_tag = tag.find("a")
                if a_tag and a_tag.get_text(" ", strip=True) == text:
                    continue

            if MONTH_PATTERN.fullmatch(text) or NEWS_SOURCE_PATTERN.match(text):
                continue

            items = current_topic.get("items")
            if tag.name in CONFIG.get("subtopic_tags"):
                if not items or items[-1].get("text") != text:
                    items.append(dict(type="subheading", text=text))

            elif tag.name in CONFIG.get("content_tags") and len(text) > 12:
                if not items or items[-1].get("text") != text:
                    items.append(dict(type="bullet", text=text))

    if current_topic and current_topic.get("items"):
        topics.append(current_topic)

    return dict(
        date=date_str,
        source_url=article_url,
        topics=topics
    )


def main():
    sections = CONFIG.get("sections")
    output = dict(
        last_checked_ist=datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        prelims=scrape_section(sections[0]),
        mains=scrape_section(sections[1])
    )

    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                old = json.load(f)
            old_p = old.get("prelims", {})
            old_m = old.get("mains", {})
            new_p = output.get("prelims", {})
            new_m = output.get("mains", {})
            same_p = (
                old_p.get("date") == new_p.get("date")
                and len(old_p.get("topics", list())) == len(new_p.get("topics", list()))
                and len(new_p.get("topics", list())) > 0
            )
            same_m = (
                old_m.get("date") == new_m.get("date")
                and len(old_m.get("topics", list())) == len(new_m.get("topics", list()))
                and len(new_m.get("topics", list())) > 0
            )
            if same_p and same_m:
                print("Already up to date.")
                return
        except Exception:
            pass

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"Done: Prelims ({len(output.get('prelims').get('topics'))} topics), Mains ({len(output.get('mains').get('topics'))} topics).")


if __name__ == "__main__":
    main()
