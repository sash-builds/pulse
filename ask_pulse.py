import anthropic
import json
import sqlite3

from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()

tools = [
    {
        "name": "list_indicators",
        "description": "List every economic indicator stored in the database, with its source, country and date range. Call this first if you are unsure which indicator names exist.",
        "input_schema": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "get_indicator_data",
        "description": "Get readings for one stored indicator between start_year and end_year, oldest first. Use list_indicators first to get the exact indicator_name.",
        "input_schema": {
            "type": "object",
            "properties": {
                "indicator_name": {"type": "string", "description": "Exact name from list_indicators"},
                "start_year": {"type": "string", "description": "Optional. Four-digit year such as 2007. First year to include."},
                "end_year": {"type": "string", "description": "Optional. Four-digit year such as 2010. Last year to include."},
                "limit": {"type": "integer", "description": "Max rows to return, oldest first (default 150, max 300)"}
            },
            "required": ["indicator_name"]
        }
    }
]


def run_tool(name, tool_input):
    conn = sqlite3.connect("pulse.db")
    cursor = conn.cursor()

    if name == "list_indicators":
        cursor.execute("""
            SELECT indicator_name, source, country, MIN(date), MAX(date), COUNT(*)
            FROM indicators
            GROUP BY indicator_name, source, country
        """)
        result = [
            {"indicator_name": r[0], "source": r[1], "country": r[2],
             "first_date": r[3], "last_date": r[4], "readings": r[5]}
            for r in cursor.fetchall()
        ]
    elif name == "get_indicator_data":
        limit = min(tool_input.get("limit", 150), 300)
        start = tool_input.get("start_year", "0000")
        end = tool_input.get("end_year", "9999")
        cursor.execute(
            "SELECT date, value FROM indicators WHERE indicator_name = ? AND substr(date, 1, 4) BETWEEN ? AND ? ORDER BY date ASC LIMIT ?",
            (tool_input["indicator_name"], start, end, limit)
        )
        result = [{"date": r[0], "value": r[1]} for r in cursor.fetchall()]
        if not result:
            cursor.execute("SELECT DISTINCT indicator_name FROM indicators")
            names = [r[0] for r in cursor.fetchall()]
            result = {"error": "No readings found. Check indicator_name and years.", "available_indicators": names}
    else:
        result = {"error": "unknown tool"}

    conn.close()
    return json.dumps(result)


def ask(question):
    messages = [{"role": "user", "content": question}]
    calls = []

    for _ in range(6):
        response = client.messages.create(
            model="claude-sonnet-5",
            max_tokens=2000,
            system="You answer questions about economic indicators. Base every number on data your tools return, and call list_indicators first to get exact names. Keep answers under 300 words. If you add historical context from general knowledge, put it in a separate final section titled 'Outside the data'. Do not forecast.",
            tools=tools,
            messages=messages
        )

        if response.stop_reason != "tool_use":
            break

        messages.append({"role": "assistant", "content": response.content})

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                print("Claude called:", block.name, block.input)
                calls.append(block.name + " " + json.dumps(block.input))
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": run_tool(block.name, block.input)
                })
        messages.append({"role": "user", "content": tool_results})
    if response.stop_reason == "max_tokens":
        print("WARNING: reply was cut off")
    for block in response.content:
        if block.type == "text":
            return block.text, calls
    return f"No text in final reply. stop_reason={response.stop_reason}, content={response.content}", calls


if __name__ == "__main__":
    answer, calls = ask("What will US unemployment be in 2028?")
    print(answer)