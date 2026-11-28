# Church Year

NOTE: opossum up to run the docker compose in apple containers.

Tools for looking up the liturgical calendar day, the Revised Common
Lectionary (RCL) Gospel reading for that day, and the Bible text for that
reading — plus a small web app that puts it all on one page.

## What's in this repo

| File | Purpose |
| --- | --- |
| [churchyear.py](churchyear.py) | Computes the liturgical day (season, week, proper, observance, color) for a given date, and looks up the RCL Gospel reference for it. Can be run standalone from the command line. |
| [lectionary_data.py](lectionary_data.py) | Hand-curated RCL Gospel readings (Years A/B/C) keyed by occasion (e.g. `proper-24`, `advent-1`, `last-epiphany`). Includes Gospel, New Testament, and Old Testament readings, with two Old Testament tracks after Pentecost. Psalm readings are not currently included. |
| [build_lectionary_db.py](build_lectionary_db.py) | Builds `lectionary.db`, a SQLite database, from `lectionary_data.py`. Re-run this after editing the data. |
| [lectionary.db](lectionary.db) | Generated SQLite database used by `churchyear.py` at lookup time. |
| [get_texts.py](get_texts.py) | Fetches a Bible passage from BibleGateway (NET, NRSVUE, MSG, NTFE translations) and renders it as Markdown. Can be run standalone. |
| [server.py](server.py) | Local web server (stdlib `http.server`, no framework) that serves the frontend and two JSON APIs: `/api/day` and `/api/upcoming`. |
| [static/](static/) | Frontend: `index.html`, `app.js`, `styles.css`. |

## Requirements

- Python 3.9+
- A virtual environment with `requests`, `beautifulsoup4`, and `markdown` installed (an existing `.venv` in this repo already has these — use `.venv/bin/python` to run any script here).

```bash
python3 -m venv .venv
.venv/bin/pip install requests beautifulsoup4 markdown
```

## Command-line usage

Look up a liturgical day and its Gospel reference:

```bash
.venv/bin/python churchyear.py 2026-09-20
```

Add `--text` to also fetch and print the Gospel text:

```bash
.venv/bin/python churchyear.py 2026-09-20 --text --translations NRSVUE
```

Fetch an arbitrary passage directly:

```bash
.venv/bin/python get_texts.py "Matthew 22:15-22" --translations NRSVUE NET
```

Rebuild the lectionary database after editing `lectionary_data.py`:

```bash
.venv/bin/python build_lectionary_db.py
```

> Note: `get_texts.py`'s reference parser only supports single-chapter
> references. Multi-chapter passages (e.g. Passion narratives like
> `Matthew 26:14-27:66`) will report an error instead of fetched text; the
> JSON Gospel reference itself is still correct in those cases.

## Running the web app locally

```bash
.venv/bin/python server.py
```

Then open `http://<this-computer-ip>:8000` in a browser on another computer
on the same local network. On the host computer, `http://127.0.0.1:8000` also
works. The page shows the liturgical
information and all four translations of the Gospel reading for the coming
Sunday, with a dropdown of upcoming Sundays and feast/holy days (next ~3
months) that updates the page when a different date is selected.

The server listens on all network interfaces by default. Set
`CHURCHYEAR_HOST=127.0.0.1` to restrict it to the host computer, or set
`CHURCHYEAR_PORT` to use a different port. If the other computer cannot
connect, allow TCP port 8000 through the host computer's firewall.

API endpoints (both return JSON and are CORS-enabled for cross-origin use):

- `GET /api/day?date=YYYY-MM-DD` — liturgical info + Gospel reference +
  Markdown/HTML for all four translations. Defaults to the coming Sunday if
  `date` is omitted.
- `GET /api/upcoming` — Sundays and other non-ordinary liturgical days for
  the next ~3 months, as `{date, display_title}` pairs.

## Deploying

`server.py` is a plain Python process (`ThreadingHTTPServer`); for anything
beyond local use, run it behind a process manager and reverse proxy with
TLS, e.g.:

- A small VPS: run via `systemd`, put nginx or Caddy in front for HTTPS.
- A PaaS (Render, Fly.io, PythonAnywhere, etc.): point it at `server.py` as
  the start command.

Whatever you choose, the deployment needs a stable public **HTTPS** URL,
since the frontend below (and any embedding site) will call it over HTTPS.

### Embedding on a WordPress + Elementor site

WordPress is PHP-based and can't run this Python app directly, so the
practical options are:

1. **Host the API separately, embed the frontend via an HTML widget
   (recommended).**
   - Deploy `server.py` publicly over HTTPS (see above). CORS is already
     enabled on the JSON endpoints (`Access-Control-Allow-Origin: *`), so
     browser-side `fetch()` calls from your WordPress domain will work.
   - In Elementor, add an **HTML widget** to the page and paste in the body
     markup from `static/index.html` plus a `<script>` adapted from
     `static/app.js`, changing every `fetch("/api/...")` call to the
     absolute hosted URL (e.g. `https://your-api-host.com/api/day`).
   - Move the rules from `static/styles.css` into Elementor's page/widget
     "Custom CSS" if you want them to apply, since the external stylesheet
     won't be loaded automatically.
   - The API and the WordPress site must both be served over HTTPS to avoid
     mixed-content errors in the browser.

2. **Iframe embed (fastest, least flexible).**
   - Deploy `server.py` publicly as above.
   - In Elementor, use an HTML widget with:
     `<iframe src="https://your-api-host.com/" style="width:100%;border:0;height:900px;"></iframe>`
   - Styling comes entirely from `static/styles.css`, isolated from the rest
     of the WordPress theme.

3. **Native WordPress plugin (most integrated, most work).**
   - Write a small plugin that calls the hosted API server-side with
     `wp_remote_get()` (avoids exposing the API publicly and avoids CORS
     entirely) and registers a shortcode, e.g. `[church_year]`.
   - Drop `[church_year]` into any page/template using Elementor's
     Shortcode widget, so it inherits the site's theme styling naturally.

## Selecting readings in the web app

Use **Find readings by** to switch between upcoming dates, a liturgical selection,
and a free-form Bible passage. Liturgical selection offers Years A/B/C, seasons,
and every occasion in the installed database (68 per year). Fixed observances
outside the seasonal lists appear under Holy Days. Reading type and Old Testament
track controls apply to both date and liturgical selections.

Free-form entries accept full book names (case insensitive), single verses,
verse ranges, whole chapters, chapter-spanning ranges, and comma/semicolon-separated
selections. Examples: `Psalm 23`, `John 3:16-21`, `Matthew 26:14-27:66`, and
`Genesis 2:15-17; 3:1-7`. The web app also handles the database's optional-verse
parentheses. Verse-letter suffixes retrieve the full numbered verse.

Both modes display the same translations and copyrights. NTFE is offered only
for New Testament passages. Text availability depends on BibleGateway and the
selected translation; invalid or unavailable passages show an error. The web
parser supports chapter-spanning references; the older command-line parser's
single-chapter limitation still applies.

Additional APIs: `/api/catalog?cycle=A`,
`/api/selection?cycle=A&occasion=advent-1`,
`/api/text?cycle=A&occasion=advent-1&reading=gospel`, and
`/api/passage?reference=John%203%3A16-21`.

Run regression checks with `.venv/bin/python -m unittest -v test_readings`.
