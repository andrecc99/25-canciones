# 25 días · 25 canciones keepsake

A keepsake page for a 25-day song challenge between André and his girlfriend.
Prompts are in `songs.csv`, one per day, in grid order (left to right, top to bottom).

## How it works
- `songs.csv` is the only data source. Columns: day, prompt, his_link, hers_link, his_note, hers_note. Only André edits it.
- `build_page.py` reads the CSV, fetches title, artist and cover through the public Spotify/YouTube oEmbed endpoints, caches the results in `cache.json`, and embeds the covers as base64 in `docs/index.html`, which GitHub Pages publishes at https://andrecc99.github.io/25-canciones/.
- `template.html` holds the design. The script replaces `/*__DATA__*/null` with the JSON data.
- Still to build: `make_playlist.py` (spotipy) to make a Spotify playlist of all 50 songs, with a Spotify match for each YouTube-only song that André confirms.

## How to work with André
- He knows R well and is learning Python. Write code in Python and compare it to R when that helps.
- Ask clarifying questions before you start.
- Explain step by step, including why the approach you recommend is the best one.
- Be a tutor, not a vibe coder: make small changes he can follow, and explain each one.
