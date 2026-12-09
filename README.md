# 25 días · 25 canciones: keepsake page

## Files
- `songs.csv`: your data. One row per day. Fill `his_link` / `hers_link` (Spotify or YouTube, any form of the link is fine), and optionally `his_note` / `hers_note`.
- `build_page.py`: reads the CSV, fetches title, artist and cover for each link, writes the page.
- `template.html`: the page design. The script pastes the data into it.
- `cache.json` (created on first run): saved song info, so each song is fetched only once.
- `docs/index.html` (output): the keepsake. One file, published with GitHub Pages at https://andrecc99.github.io/25-canciones/

## First run (once)
```bash
cd path/to/song-challenge
python -m venv .venv                 # a private library for this project, like renv in R
# Windows:  .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate
pip install pandas requests
python build_page.py
```

## Every day
1. Paste the two new links into the next row of `songs.csv`.
2. `python build_page.py`
3. Publish it: `git add -A`, `git commit -m "Day N"`, `git push`. The site updates within a minute or two.

## Things to try, to learn
- Run it once and open `cache.json` to see what the internet returned.
- Change `HIS_NAME` / `HERS_NAME` at the top of the script.
- In a Python shell: `import build_page as b; b.parse_link("https://youtu.be/1OEron4rXfk?si=abc")`. This is how you test one function in isolation, like running one line of R in the console.
