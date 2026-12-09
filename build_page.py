"""
build_page.py  -  turns songs.csv into one self-contained keepsake page.

Run it from the folder that holds songs.csv and template.html:
    python build_page.py

Pipeline (think of it like an R script: read -> mutate -> write):
    1. read songs.csv with pandas                      (readr::read_csv)
    2. for every link, get title / artist / cover art  (httr::GET + jsonlite)
       - results are saved in cache.json so we only ask the internet once per song
    3. put all rows into one JSON object               (jsonlite::toJSON)
    4. paste that JSON into template.html and write     (glue / sprintf)
       memoria_25_canciones.html
"""

import base64
import html
import json
import re
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------------------
# 0. Settings you can change
# ---------------------------------------------------------------------------
HIS_NAME = "André"
HERS_NAME = "Nao"
TITLE = "25 días · 25 canciones"
START_DATE = date(2026, 11, 21)  # day 1 of the challenge; each next song is one day later

HERE = Path(__file__).parent
CSV_PATH = HERE / "songs.csv"
TEMPLATE_PATH = HERE / "template.html"
CACHE_PATH = HERE / "cache.json"
# GitHub Pages serves the docs/ folder as a website and opens index.html by default.
OUT_PATH = HERE / "docs" / "index.html"

# Some sites refuse requests that don't look like a browser, so we send a normal browser name.
HEADERS = {"User-Agent": "Mozilla/5.0 (song-memory-page)"}

# 30-second previews come from Apple's free iTunes Search API (no login, no key).
ITUNES_URL = "https://itunes.apple.com/search"
# If a preview is the wrong song, write your own search words here, keyed like cache.json.
# Changing a line makes the script search that song again on the next run.
# An empty string "" means: this song gets no preview (better silent than the wrong song).
PREVIEW_SEARCH = {
    "youtube:1bAxYmFpIiU": "Self Love Metro Boomin Coi Leray",
    "youtube:1OEron4rXfk": "",            # Summer Wine: not on iTunes
    "spotify:5YJ4BVvTFmVCxUyhKejHfR": "",  # Pa' Que Retozen: only covers on iTunes
    "spotify:4j4w4CXm6BSr0s25wAWrrX": "",  # Bichiyal: not on iTunes
    "spotify:2uflssWlCaJ6CbTMOsUpNI": "",  # Aguacero (Bad Bunny): not on iTunes
}


# ---------------------------------------------------------------------------
# 1. Recognise the link type
# ---------------------------------------------------------------------------
def parse_link(url: str) -> dict | None:
    """Return {'source': 'spotify'|'youtube', 'id': ..., 'url': clean_url} or None.

    Regular expressions here play the same role as stringr::str_match in R.
    """
    if not isinstance(url, str) or not url.strip():
        return None  # empty cell in the CSV (pandas reads it as NaN, a float)
    url = url.strip()

    m = re.search(r"open\.spotify\.com/(?:intl-\w+/)?track/([A-Za-z0-9]+)", url)
    if m:
        track_id = m.group(1)
        return {"source": "spotify", "id": track_id,
                "url": f"https://open.spotify.com/track/{track_id}"}

    m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([\w-]{11})", url)
    if m:
        video_id = m.group(1)
        return {"source": "youtube", "id": video_id,
                "url": f"https://www.youtube.com/watch?v={video_id}"}

    print(f"  ! I don't recognise this link, skipping it: {url}")
    return None


# ---------------------------------------------------------------------------
# 2. Ask Spotify / YouTube for the song details
# ---------------------------------------------------------------------------
def image_to_data_uri(image_url: str) -> str:
    """Download an image and turn it into text (base64) so it lives INSIDE the html file.

    That is what makes the page work offline forever, even if the song disappears online.
    """
    r = requests.get(image_url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    mime = r.headers.get("Content-Type", "image/jpeg").split(";")[0]
    return f"data:{mime};base64," + base64.b64encode(r.content).decode("ascii")


def fetch_spotify(link: dict) -> dict:
    # oEmbed is a public "describe this link" endpoint: no login, no API key.
    r = requests.get("https://open.spotify.com/oembed",
                     params={"url": link["url"]}, headers=HEADERS, timeout=15)
    r.raise_for_status()
    data = r.json()  # like jsonlite::fromJSON -> a dict (a named list in R)

    # oEmbed has the song title and cover, but not the artist.
    # The track page's <meta property="og:description"> reads "Artist · Album · Song · Year",
    # so we take the first piece of that.
    artist = ""
    try:
        page = requests.get(link["url"], headers=HEADERS, timeout=15).text
        m = re.search(r'<meta property="og:description" content="([^"]+)"', page)
        if m:
            # The page's HTML writes ' as &#x27;, so we decode it: "Her&#x27;s" -> "Her's"
            artist = html.unescape(m.group(1).split(" · ")[0])
    except requests.RequestException:
        pass  # the artist is a nice-to-have, so we keep going without it

    return {"title": data.get("title", ""), "artist": artist,
            "cover": image_to_data_uri(data["thumbnail_url"])}


def fetch_youtube(link: dict) -> dict:
    r = requests.get("https://www.youtube.com/oembed",
                     params={"url": link["url"], "format": "json"},
                     headers=HEADERS, timeout=15)
    r.raise_for_status()
    data = r.json()
    # YouTube gives the channel name, which for music videos is usually the artist ("X - Topic", "XVEVO").
    artist = re.sub(r"(VEVO| - Topic)$", "", data.get("author_name", "")).strip()
    return {"title": data.get("title", ""), "artist": artist,
            "cover": image_to_data_uri(f"https://i.ytimg.com/vi/{link['id']}/hqdefault.jpg")}


def find_preview(title: str, artist: str, term: str | None = None) -> dict:
    """Search iTunes for a 30-second preview clip. Returns the clip link plus what it matched.

    We try the full title first, then a shorter one, because titles like
    'Hoist the Colours - From "Pirates..."' are too long for a search to match.
    """
    title = html.unescape(title)                   # "Her&#x27;s" -> "Her's"
    artist = html.unescape(artist).split(",")[0]   # first artist is enough to search
    if term:
        terms = [term]  # your own words from PREVIEW_SEARCH
    else:
        # drop "(...)", "[...]" and " - From ..." / " - Soundtrack ..." endings
        short = re.sub(r"\s*[(\[].*?[)\]]|\s+-\s+(From|Soundtrack).*", "", title)
        terms = [f"{title} {artist}", f"{short} {artist}"]

    fallback = None  # best guess by another artist, used only if nothing better turns up
    for t in terms:  # like a for loop in R: stop at the first search that finds the right artist
        time.sleep(3)  # Apple allows about 20 searches a minute; faster gives "429 Too Many Requests"
        try:
            r = requests.get(ITUNES_URL, params={"term": t, "entity": "song", "limit": 5},
                             headers=HEADERS, timeout=15)
            r.raise_for_status()
            results = r.json()["results"]
        except requests.RequestException as e:
            print(f"    ! preview search failed, will retry next run: {e}")
            return {}  # nothing saved, so the next run tries again
        # iTunes sometimes ranks covers first, so prefer a result by the same artist.
        # (like dplyr::filter(str_detect(tolower(artistName), tolower(artist))))
        same = [x for x in results if artist.lower() in x["artistName"].lower()]
        if same or term:  # with your own words, trust the top result
            hit = (same or results)[0]
            break
        if results and fallback is None:
            fallback = (results[0], t)
    else:  # for/else: runs only when the loop ended without `break`
        if fallback is None:
            print(f"    ! no preview found for: {title} — {artist}")
            return {"preview": "", "preview_match": "", "preview_term": terms[-1]}
        hit, t = fallback
        print("    ? different artist, please check:")

    match = f"{hit['trackName']} — {hit['artistName']}"
    print(f"    preview: {match}")
    return {"preview": hit.get("previewUrl", ""), "preview_match": match, "preview_term": t}


def get_song(link: dict | None, cache: dict) -> dict | None:
    """Return the song info, using the cache when we already looked it up."""
    if link is None:
        return None
    key = f"{link['source']}:{link['id']}"
    if key not in cache:
        print(f"  fetching {key}")
        try:
            fetch = fetch_spotify if link["source"] == "spotify" else fetch_youtube
            cache[key] = fetch(link)
        except Exception as e:  # network down, private video, ...
            print(f"  ! could not fetch {key}: {e}")
            # We don't cache the failure, so the next run tries again.
            return {**link, "title": "", "artist": "", "cover": ""}

    # Look up the preview once (or again if you changed its line in PREVIEW_SEARCH).
    song = cache[key]
    term = PREVIEW_SEARCH.get(key)
    if term == "":  # you said: no preview for this one
        song.update(preview="", preview_match="", preview_term="")
    elif "preview" not in song or (term and song.get("preview_term") != term):
        song.update(find_preview(song["title"], song["artist"], term))  # edits the cache in place

    return {**link, **song}  # {**a, **b} merges two dicts, like modifyList(a, b) in R


# ---------------------------------------------------------------------------
# 3. Main pipeline
# ---------------------------------------------------------------------------
def main() -> None:
    songs = pd.read_csv(CSV_PATH, dtype=str).fillna("")
    cache = json.loads(CACHE_PATH.read_text("utf-8")) if CACHE_PATH.exists() else {}

    days = []
    for row in songs.itertuples(index=False):  # one named tuple per row, like purrr::pmap
        print(f"Day {row.day}: {row.prompt}")
        days.append({
            "day": int(row.day),
            # day 1 -> START_DATE, day 2 -> one day later... (like start + days(day - 1) in lubridate)
            # .isoformat() writes it as "2026-11-21"; the page turns that into Spanish text.
            "date": (START_DATE + timedelta(days=int(row.day) - 1)).isoformat(),
            "prompt": row.prompt,
            "his": get_song(parse_link(row.his_link), cache),
            "hers": get_song(parse_link(row.hers_link), cache),
            "his_note": row.his_note,
            "hers_note": row.hers_note,
        })

    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), "utf-8")

    payload = {"title": TITLE, "his_name": HIS_NAME, "hers_name": HERS_NAME, "days": days}
    # "</" inside a <script> tag could end it early, so we escape it.
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    html = TEMPLATE_PATH.read_text("utf-8").replace("/*__DATA__*/null", payload_json)
    OUT_PATH.parent.mkdir(exist_ok=True)  # create docs/ the first time, like dir.create() in R
    OUT_PATH.write_text(html, "utf-8")

    done = sum(1 for d in days if d["his"] or d["hers"])
    print(f"\nDone: {done}/25 days filled -> {OUT_PATH.name}")


if __name__ == "__main__":  # only runs when you call the file directly, not when imported
    main()
