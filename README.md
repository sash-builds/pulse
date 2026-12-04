# pulse: economic indicators (in progress)

a small tool for asking plain-english questions about us and uk economic data. data from three public sources goes into one sqlite table, and claude answers each question by choosing which data to look up. it reports trends and historical context. it does not forecast.

![pulse home page](screenshots/pulse-home.png)

## why i'm building it

i'm interested in economics and wanted to work with real macro data instead of only reading about it. i wanted to see how the us and uk economies behaved in past recessions, and to learn how an ai model can be given tools to look things up instead of guessing from memory. i chose "trends and context" over "predictions" on purpose: a chat model's guess about next quarter is not a forecast, so the tool only describes what the data shows.

## status

**works now**
- fetches data from three sources, each with a different format, and converts it all into one shared format
- stores it in a single sqlite table without duplicates
- lets claude answer a question by calling two tools that read the database
- a web page for asking questions, with the answer shown as a table and a list of which tools claude called

**not done yet**
- only 4 data series so far
- more sources, such as the world bank and the bank of england
- a tool that does the comparison arithmetic in python (see limitations)
- deployment to a server, and tests

![an answer with a rendered table](screenshots/pulse-answer.png)

## data currently in it

as of december 2026: 4 indicators, 1,573 readings, 3 sources.

| indicator | source | country | range | readings |
|---|---|---|---|---|
| gdp growth, quarter on quarter | ons | uk | 1955 q2 to 2026 q3 | 286 |
| gdp growth, quarter on quarter | fred | us | 1947-04-01 to 2026-07-01 | 318 |
| unemployment rate | fred | us | 1948-01-01 to 2026-10-01 | 945 |
| unemployment rate | bls | us | 2023-01-01 to 2024-12-01 | 24 |

us gdp growth comes from fred's real gdp series using its percent-change option, so it measures the same thing as the uk series (quarter on quarter, not annualised).

![tool calls and database contents](screenshots/pulse-trace.png)

## how it works

1. `pulse.py` has one function per source. fred returns flat json, bls returns nested json through a post request, and ons returns csv with metadata rows at the top (the old ons api was retired in 2024, so it uses the csv download instead). each function returns the same `{date, value}` list.
2. the data is saved to a table with a unique key on source, indicator and date, so running it again only adds new readings. missing values are skipped.
3. `ask_pulse.py` gives claude two tools, `list_indicators` and `get_indicator_data`. claude asks for a tool, the code runs the query, the result goes back to claude, and this repeats (at most 6 rounds) until claude writes an answer.
4. the system prompt tells claude to use numbers only from the tools, to put anything from general knowledge in a separate "outside the data" section, and not to forecast.
5. `app.py` is a flask page around it. to control cost, questions are capped at 300 characters, each visitor gets 5 questions an hour, there is a daily cap of 100, and repeated questions are answered from a one-hour cache. answers are escaped before they are shown.

## tech stack

python, flask, sqlite, html/css/javascript, the fred, bls and ons data sources, and the anthropic (claude) api.

## running it yourself

1. clone the repo and open the folder.
2. create and activate a virtual environment:
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. install the dependencies:
   ```
   pip install -r requirements.txt
   ```
4. copy `.env.example` to `.env` and fill it in. you need an anthropic key, a free fred key (from fred.stlouisfed.org) and a free bls key (registration on data.bls.gov). ons needs no key.
5. fetch the data:
   ```
   python pulse.py
   ```
6. start the app and open http://127.0.0.1:5001:
   ```
   python app.py
   ```

each question can make several api calls, so it costs a little.

## limitations

- claude is reliable at fetching the data and less reliable at the arithmetic around it. i checked its answers against the database. the numbers in its tables matched exactly, but in one answer it described the uk as having four consecutive negative quarters in one paragraph and five in another. the fix is a tool that computes comparisons in python so the model does not have to count.
- text under "outside the data" comes from the model's general knowledge, not the database, and i have not checked it.
- the bls series measures the same thing as the fred unemployment series and only covers two years.
- dates differ between sources (`2008-10-01` from fred, `2008 q4` from ons). year-based queries work around this, but a clean date column would be better.
- there is no uk unemployment series yet, so questions about it cannot be answered.
- not deployed, and there are no tests.

## what i learned

- three apis can return the same kind of data in three different formats, and a small function per source can turn them into one shared shape.
- tool use is a loop, not a single request: the model asks for a tool, the code runs it, and the result goes back.
- when one of my tool definitions was missing, claude guessed indicator names instead of looking them up, so the model can only use what it is told about.
- the ons api i first tried had been retired, so i had to check the current documentation and switch to its csv download.
- an ai answer should be checked against the data, because the figures were right but the counting around them was sometimes wrong.
- keeping keys out of code with a `.env` file and `.gitignore`.

## next steps

- add world bank and bank of england series, and a uk unemployment series
- add a tool that computes cumulative change and runs of consecutive declines in python
- deploy it, and add tests