import os
import sqlite3
import time
from html import escape

import markdown
from flask import Flask, request

from ask_pulse import ask

app = Flask(__name__)

MAX_QUESTION_LENGTH = 300
MAX_PER_HOUR = 5
DAILY_CAP = 100
CACHE_SECONDS = 3600

EXAMPLES = [
    ("US vs UK GDP, 2008-09", "How did US and UK GDP growth compare during 2008 and 2009?"),
    ("US unemployment, 2008", "How did US unemployment behave around the 2008 financial crisis?"),
    ("US unemployment, 2020", "What happened to US unemployment during 2020?"),
    ("US vs UK GDP, 2020", "Compare US and UK GDP growth in 2020."),
]

visits = {}
answer_cache = {}
daily = {"day": "", "count": 0}


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PULSE | Economic indicators</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=Instrument+Serif&display=swap" rel="stylesheet">
<style>
  :root {
    --bg: #0D1117;
    --panel: #141A22;
    --line: #242D39;
    --text: #E7EBF0;
    --muted: #8B96A5;
    --accent: #F0B84A;
    --accent-soft: rgba(240, 184, 74, 0.14);
  }

  * { box-sizing: border-box; }

  body {
    margin: 0;
    background: radial-gradient(1100px 480px at 50% -10%, #1B2431 0%, var(--bg) 62%) no-repeat, var(--bg);
    color: var(--text);
    font-family: "IBM Plex Sans", system-ui, sans-serif;
    font-size: 16px;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }

  .wrap { max-width: 880px; margin: 0 auto; padding: 0 1.25rem 4rem; }

  /* ---------- Header ---------- */

  header { padding: 3.5rem 0 1rem; }

  .eyebrow {
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--muted);
  }

  .tag {
    margin-left: 0.6rem;
    padding: 0.15rem 0.5rem;
    border: 1px solid var(--accent);
    border-radius: 999px;
    color: var(--accent);
  }

  h1 {
    font-family: "Instrument Serif", Georgia, serif;
    font-weight: 400;
    font-size: clamp(3.75rem, 12vw, 6.5rem);
    line-height: 0.9;
    letter-spacing: -0.02em;
    margin: 0.6rem 0 0.8rem;
  }

  .lede { color: var(--muted); max-width: 58ch; margin: 0; font-size: 1.05rem; }

  .pulse-line { display: block; width: 100%; height: auto; margin-top: 1.5rem; }

  .pulse-line path {
    fill: none;
    stroke: var(--accent);
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
    stroke-dasharray: 1;
    stroke-dashoffset: 1;
    animation: draw 2.2s ease-out forwards;
  }

  @keyframes draw { to { stroke-dashoffset: 0; } }

  /* ---------- Stats ---------- */

  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.75rem; margin: 1.25rem 0 1.75rem; }

  .stat { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 0.9rem 1.1rem; }

  .stat-value { font-family: "IBM Plex Mono", monospace; font-size: 1.6rem; font-weight: 500; }

  .stat-label {
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
  }

  /* ---------- Ask form ---------- */

  .ask { display: flex; gap: 0.5rem; }

  .ask input {
    flex: 1;
    min-width: 0;
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 10px;
    color: var(--text);
    font: inherit;
    padding: 0.95rem 1rem;
  }

  .ask input::placeholder { color: var(--muted); }

  .ask input:focus {
    outline: none;
    border-color: var(--accent);
    box-shadow: 0 0 0 3px var(--accent-soft);
  }

  .ask button {
    background: var(--accent);
    color: #1A1306;
    border: none;
    border-radius: 10px;
    font: inherit;
    font-weight: 600;
    padding: 0 1.5rem;
    cursor: pointer;
  }

  .ask button:hover { filter: brightness(1.08); }
  .ask button:disabled { opacity: 0.65; cursor: progress; }

  .examples { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-top: 0.9rem; }

  .examples-label {
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
  }

  .example {
    background: transparent;
    border: 1px solid var(--line);
    border-radius: 999px;
    color: var(--muted);
    font: inherit;
    font-size: 13px;
    padding: 0.35rem 0.8rem;
    cursor: pointer;
    transition: border-color 120ms ease, color 120ms ease;
  }

  .example:hover { border-color: var(--accent); color: var(--text); }

  /* ---------- Cards ---------- */

  .card {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 1.4rem 1.5rem;
    margin-top: 1.1rem;
  }

  .card-label, summary {
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--accent);
  }

  .card-label { margin-bottom: 0.8rem; }

  .notice { border-color: var(--accent); }
  .notice p { margin: 0; }

  .prose { overflow-x: auto; }
  .prose p { margin: 0.6rem 0; line-height: 1.65; }
  .prose strong { color: #fff; }
  .prose ul { padding-left: 1.2rem; }

  .prose h2 {
    font-family: "Instrument Serif", Georgia, serif;
    font-weight: 400;
    font-size: 1.7rem;
    line-height: 1.15;
    margin: 0 0 0.6rem;
  }

  .prose h3 { font-size: 1rem; margin: 1.3rem 0 0.4rem; }

  .prose table, .coverage-table {
    width: 100%;
    border-collapse: collapse;
    margin: 0.9rem 0;
    font-family: "IBM Plex Mono", monospace;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }

  .prose th, .coverage-table th {
    text-align: left;
    font-size: 11px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
    font-weight: 500;
    padding: 0.5rem 0.7rem;
    border-bottom: 1px solid var(--line);
  }

  .prose td, .coverage-table td { padding: 0.5rem 0.7rem; border-bottom: 1px solid var(--line); }
  .prose tr:nth-child(even) td, .coverage-table tr:nth-child(even) td { background: rgba(255, 255, 255, 0.025); }
  .num { text-align: right; }

  /* ---------- Tool trace ---------- */

  .trace ol { list-style: none; margin: 0; padding: 0; counter-reset: step; }

  .trace li {
    counter-increment: step;
    display: flex;
    gap: 0.8rem;
    align-items: baseline;
    padding: 0.55rem 0;
    border-bottom: 1px solid var(--line);
  }

  .trace li:last-child { border-bottom: none; }

  .trace li::before {
    content: counter(step);
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
    color: var(--accent);
    min-width: 1rem;
  }

  .trace code { font-family: "IBM Plex Mono", monospace; font-size: 13px; }

  .trace span {
    font-family: "IBM Plex Mono", monospace;
    font-size: 12px;
    color: var(--muted);
    word-break: break-all;
  }

  /* ---------- Coverage ---------- */

  summary { cursor: pointer; list-style: none; }
  summary::-webkit-details-marker { display: none; }
  summary::after { content: "+"; float: right; }
  details[open] summary::after { content: "-"; }
  .coverage .muted { color: var(--muted); }
  .coverage > :last-child { overflow-x: auto; display: block; }

  /* ---------- Footer ---------- */

  footer {
    margin-top: 2.5rem;
    padding-top: 1.25rem;
    border-top: 1px solid var(--line);
    color: var(--muted);
    font-size: 13px;
    max-width: 70ch;
  }

  @media (max-width: 560px) {
    .ask { flex-direction: column; }
    .ask button { padding: 0.85rem 1.5rem; }
    .stat-value { font-size: 1.3rem; }
  }

  @media (prefers-reduced-motion: reduce) {
    .pulse-line path { animation: none; stroke-dashoffset: 0; }
    * { transition: none !important; }
  }
</style>
</head>
<body>
<div class="wrap">

  <header>
    <div class="eyebrow">Economic indicators <span class="tag">In progress</span></div>
    <h1>PULSE</h1>
    <p class="lede">Ask a question about US and UK economic data. Claude decides which series to look up, and every number in the answer comes from the database below.</p>
    <svg class="pulse-line" viewBox="0 0 800 60" aria-hidden="true">
      <path pathLength="1" d="M0 34 H250 L272 34 L290 10 L314 56 L332 34 H470 L488 26 L504 42 L518 34 H800"/>
    </svg>
  </header>

  <div class="stats"><!--STATS--></div>

  <form method="post" id="ask-form" class="ask">
    <input type="text" id="question" name="question" maxlength="300" required autocomplete="off"
           placeholder="Ask about US or UK unemployment and GDP growth" value="<!--QUESTION-->">
    <button type="submit" id="ask-button">Ask</button>
  </form>

  <div class="examples"><span class="examples-label">Try</span><!--EXAMPLES--></div>

  <!--RESULT-->

  <details class="card coverage" open>
    <summary>What is in the database</summary>
    <!--COVERAGE-->
  </details>

  <footer>
    PULSE reports trends and historical context from the data above. It does not forecast.
    Data: FRED (Federal Reserve Bank of St. Louis), US Bureau of Labor Statistics, UK Office for National Statistics.
    Built with Python, Flask, SQLite and the Claude API.
  </footer>

</div>

<script>
  const form = document.getElementById("ask-form");
  const input = document.getElementById("question");
  const button = document.getElementById("ask-button");

  document.querySelectorAll(".example").forEach(chip => {
    chip.addEventListener("click", () => {
      input.value = chip.dataset.q;
      form.requestSubmit();
    });
  });

  form.addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = "Reading the data...";
  });

  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = "Ask";
  });
</script>
</body>
</html>"""


def within_hourly_limit(ip):
    now = time.time()
    recent = [t for t in visits.get(ip, []) if now - t < 3600]
    if len(recent) >= MAX_PER_HOUR:
        visits[ip] = recent
        return False
    recent.append(now)
    visits[ip] = recent
    return True


def within_daily_cap():
    today = time.strftime("%Y-%m-%d")
    if daily["day"] != today:
        daily["day"] = today
        daily["count"] = 0
    if daily["count"] >= DAILY_CAP:
        return False
    daily["count"] += 1
    return True


def answer_question(question, ip):
    key = " ".join(question.lower().split())

    cached = answer_cache.get(key)
    if cached and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1], cached[2], None

    if not within_hourly_limit(ip):
        return None, None, "You've reached the hourly limit. Try again later."
    if not within_daily_cap():
        return None, None, "PULSE has reached its daily limit. Try again tomorrow."

    try:
        answer, calls = ask(question)
    except Exception as e:
        print("ask failed:", e)
        return None, None, "Something went wrong. Try again."

    answer_cache[key] = (time.time(), answer, calls)
    return answer, calls, None


def get_coverage():
    try:
        conn = sqlite3.connect("pulse.db")
        cursor = conn.cursor()
        cursor.execute("""
            SELECT indicator_name, source, country, MIN(date), MAX(date), COUNT(*)
            FROM indicators
            GROUP BY indicator_name, source, country
            ORDER BY country, indicator_name
        """)
        rows = cursor.fetchall()
        conn.close()
        return rows
    except sqlite3.OperationalError:
        return []


def build_stats(rows):
    indicators = len(rows)
    readings = sum(row[5] for row in rows)
    sources = len({row[1] for row in rows})
    return f"""
    <div class="stat"><div class="stat-value">{indicators}</div><div class="stat-label">Indicators</div></div>
    <div class="stat"><div class="stat-value">{readings:,}</div><div class="stat-label">Readings</div></div>
    <div class="stat"><div class="stat-value">{sources}</div><div class="stat-label">Sources</div></div>"""


def build_coverage(rows):
    if not rows:
        return '<p class="muted">No data yet. Run <code>python pulse.py</code> to fetch it.</p>'

    body = ""
    for name, source, country, first, last, count in rows:
        body += f"""<tr>
            <td>{escape(name)}</td>
            <td>{escape(source)}</td>
            <td>{escape(country)}</td>
            <td>{escape(first)} to {escape(last)}</td>
            <td class="num">{count:,}</td>
        </tr>"""

    return f"""<table class="coverage-table">
        <thead><tr><th>Indicator</th><th>Source</th><th>Country</th><th>Range</th><th class="num">Readings</th></tr></thead>
        <tbody>{body}</tbody>
    </table>"""


def build_examples():
    chips = ""
    for label, question in EXAMPLES:
        chips += f'<button type="button" class="example" data-q="{escape(question)}">{escape(label)}</button>'
    return chips


def build_notice(message):
    return f'<section class="card notice"><p>{escape(message)}</p></section>'


def build_answer(answer, calls):
    safe_text = escape(answer).replace("](", "] (")
    body = markdown.markdown(safe_text, extensions=["tables"])

    steps = ""
    for call in calls:
        name, _, args = call.partition(" ")
        steps += f"<li><code>{escape(name)}</code><span>{escape(args)}</span></li>"

    return f"""
    <section class="card answer">
      <div class="card-label">Answer</div>
      <div class="prose">{body}</div>
    </section>
    <section class="card trace">
      <div class="card-label">How Claude got this</div>
      <ol>{steps}</ol>
    </section>"""


@app.route("/", methods=["GET", "POST"])
def home():
    result = ""
    question = ""

    if request.method == "POST":
        question = request.form.get("question", "").strip()

        if len(question) > MAX_QUESTION_LENGTH:
            result = build_notice("Please keep questions under " + str(MAX_QUESTION_LENGTH) + " characters.")
        elif question:
            answer, calls, error = answer_question(question, request.remote_addr)
            if error:
                result = build_notice(error)
            else:
                result = build_answer(answer, calls)

    coverage = get_coverage()
    page = PAGE.replace("<!--STATS-->", build_stats(coverage))
    page = page.replace("<!--EXAMPLES-->", build_examples())
    page = page.replace("<!--COVERAGE-->", build_coverage(coverage))
    page = page.replace("<!--QUESTION-->", escape(question))
    page = page.replace("<!--RESULT-->", result)
    return page


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG") == "1"
    app.run(port=5001, debug=debug)