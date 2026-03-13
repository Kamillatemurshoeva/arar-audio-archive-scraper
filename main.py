#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import csv
import json
import re
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

BASE_URL = "https://arar.sci.am"
START_URL = "https://arar.sci.am/dlibra/results?q=&action=SimpleSearchAction&type=-6&p=0&qf1=collections:7"
LIST_URL = "https://arar.sci.am/dlibra/results?q=&action=SimpleSearchAction&type=-6&p={}&qf1=collections:7"

HEADERS = {"User-Agent": "Mozilla/5.0"}
DELAY = 1


def clean(text):
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def get_html(url):
    time.sleep(DELAY)
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.text


def get_ids(url):
    m = re.search(r"/publication/(\d+)/edition/(\d+)", url)
    if m:
        return m.group(1), m.group(2)
    return "", ""


def get_item_links(html):
    soup = BeautifulSoup(html, "html.parser")
    links = []

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/dlibra/publication/" in href and "/edition/" in href:
            links.append(urljoin(BASE_URL, href))

    return list(dict.fromkeys(links))


def get_lines(html):
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n")
    lines = [clean(x) for x in text.split("\n")]
    return [x for x in lines if x]


def build_field_map(lines):
    fields = {}
    current = None
    values = []

    for line in lines:

        if ":" in line and not line.endswith(":"):
            left, right = line.split(":", 1)
            left = clean(left)
            right = clean(right)

            if left and right and len(left) < 80:
                fields[left] = right
                current = None
                values = []
                continue

        m = re.match(r"^([A-Za-zԱ-Ֆա-ֆА-Яа-я().'\- /]+):$", line)
        if m:
            if current:
                fields[current] = clean(" ".join(values))
            current = m.group(1).strip()
            values = []
            continue

        if current:
            values.append(line)

    if current:
        fields[current] = clean(" ".join(values))

    return fields


def pick(fields, names):
    for n in names:
        if n in fields and fields[n]:
            return fields[n]
    return ""


def year_from_text(text):
    m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", text)
    if m:
        return int(m.group(1))
    return None


def parse_item(url):

    html = get_html(url)
    lines = get_lines(html)
    fields = build_field_map(lines)

    pub_id, ed_id = get_ids(url)

    soup = BeautifulSoup(html, "html.parser")

    title = pick(fields, ["Title", "Վերնագիր", "Заглавие", "Название"])

    if not title:
        meta = soup.find("meta", attrs={"property": "og:title"})
        if meta:
            title = clean(meta.get("content"))

    creator = pick(fields, ["Creator", "Author", "Ստեղծող", "Հեղինակ", "Автор"])
    corporate = pick(fields, ["Corporate Creators"])
    contributor = pick(fields, ["Contributor(s)", "Contributor"])

    description = pick(fields, ["Abstract", "Description", "Ամփոփում", "Описание"])

    date = pick(fields, ["Date of publication", "Date", "Дата"])
    year = year_from_text(date)

    type_value = pick(fields, ["Type", "Տեսակ", "Тип"])
    language = pick(fields, ["Language", "Լեզու", "Язык"])
    note = pick(fields, ["General note", "Note"])
    subjects = pick(fields, ["Subject and keywords", "Subjects", "Keywords"])

    official_url = pick(fields, ["Official URL"])

    media_url = ""
    for a in soup.find_all("a", href=True):
        href = urljoin(BASE_URL, a["href"])
        if href.endswith(".mp4") or href.endswith(".pdf"):
            media_url = href
            break

    record = {
        "id": ed_id or pub_id or url,
        "publication_id": pub_id,
        "edition_id": ed_id,
        "title": title,
        "author_creator": creator,
        "corporate_creators": corporate,
        "contributors": contributor,
        "description_abstract": description,
        "date_period": date,
        "year": year,
        "type": type_value,
        "language": language,
        "general_note": note,
        "subject_keywords": subjects,
        "official_url": official_url,
        "media_url": media_url,
        "url_original_object": url,
    }

    return record


def collect_links():

    links = []
    seen = set()

    for page in range(50):

        url = LIST_URL.format(page)
        html = get_html(url)

        page_links = get_item_links(html)

        new = 0

        for link in page_links:
            pub_id, ed_id = get_ids(link)
            key = ed_id or pub_id or link

            if key not in seen:
                seen.add(key)
                links.append(link)
                new += 1

        print(f"Page {page}: +{new} links (total {len(links)})")

        if new == 0:
            break

    return links


def save_csv(records):

    with open("arar_collection_7.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def save_jsonl(records):

    with open("arar_collection_7.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():

    print("Collecting links...")
    links = collect_links()

    print("\nTotal:", len(links), "\n")

    records = []

    for url in tqdm(links, desc="Scraping"):

        try:
            r = parse_item(url)

            if r["title"]:
                records.append(r)

        except Exception as e:
            print("Error:", url, e)

    save_csv(records)
    save_jsonl(records)

    print("\nSaved", len(records), "records")


if __name__ == "__main__":
    main()