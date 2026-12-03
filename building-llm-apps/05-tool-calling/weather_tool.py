"""Lab 05: LLM tool calling with a fake get_weather(city) function.

The model cannot run code. When you send it a list of tools, it can reply with
a tool call instead of text: the name of a function and the arguments to pass.
This script checks those arguments, runs the function itself, sends the result
back as a message with role "tool", and calls the model again so it can write
the final answer.

get_weather() returns fixed fake data and makes no network call, so the tool
gives the same result on every run; only the model's wording varies.

Run (with the Ollama container from 01-ollama-setup running):
    python3 weather_tool.py 'Do I need an umbrella in Pune today?'
    python3 weather_tool.py 'Do I need an umbrella in Pune today?' --raw       # also print each raw reply
    python3 weather_tool.py 'Do I need an umbrella in Pune today?' --no-tools  # no tools: the model has no data
    python3 weather_tool.py 'What is the weather in Atlantis?'                 # a city the fake data lacks
"""
import argparse
import json
import sys

import requests
from pydantic import BaseModel, ConfigDict, Field, ValidationError

OLLAMA_URL = "http://localhost:11434"   # the port published by 01-ollama-setup
DEFAULT_MODEL = "llama3.2:3b"
CONNECT_TIMEOUT = 5                     # seconds allowed to open the connection
MAX_MODEL_CALLS = 3                     # the first call, the call with the tool result, and one spare

SYSTEM_PROMPT = ("You are a helpful assistant. Answer in one or two sentences. "
                 "Never guess the weather: use the get_weather tool when it is available, "
                 "and base your answer only on what it returns.")

# The tool description the model reads: a name, a plain-language description of
# what it does, and a JSON schema of its parameters. It goes in the "tools" field.
WEATHER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get today's weather and chance of rain for one city.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "A city name, for example Pune"},
            },
            "required": ["city"],
        },
    },
}

# Fixed fake data, so every run of the lab gets the same tool result. No network call is made.
FAKE_WEATHER = {
    "pune":      {"city": "Pune", "condition": "rain showers", "temperature_c": 24, "chance_of_rain_percent": 80},
    "mumbai":    {"city": "Mumbai", "condition": "humid and cloudy", "temperature_c": 31, "chance_of_rain_percent": 30},
    "delhi":     {"city": "Delhi", "condition": "clear and sunny", "temperature_c": 19, "chance_of_rain_percent": 0},
    "bengaluru": {"city": "Bengaluru", "condition": "partly cloudy", "temperature_c": 23, "chance_of_rain_percent": 10},
    "london":    {"city": "London", "condition": "drizzle", "temperature_c": 8, "chance_of_rain_percent": 70},
}


class WeatherArgs(BaseModel):
    """The arguments get_weather accepts. They are checked before the function runs."""
    model_config = ConfigDict(extra="forbid")        # reject any argument the tool does not have
    city: str = Field(min_length=1, max_length=40)   # a short, non-empty string


def get_weather(city):
    """The real function. The model never runs it: this script does."""
    key = city.split(",")[0].strip().lower()        # "Pune, India" and "pune" both find "pune"
    if key not in FAKE_WEATHER:
        return {"error": f"no weather data for {city!r}",
                "known_cities": [entry["city"] for entry in FAKE_WEATHER.values()]}
    return FAKE_WEATHER[key]


# The tools this script will run: name -> (function, class that checks its arguments).
# A name that is not in here is never run, whatever the model asks for.
TOOLS = {"get_weather": (get_weather, WeatherArgs)}


def run_tool_call(call):
    """Check one tool call from the model, then run it. Return the result as a dictionary."""
    function = call.get("function") or {}
    name = function.get("name")
    if name not in TOOLS:
        return {"error": f"unknown tool {name!r}; available tools: {sorted(TOOLS)}"}
    func, checker = TOOLS[name]
    try:
        args = checker.model_validate(function.get("arguments"))
    except ValidationError as error:
        problems = []
        for item in error.errors():
            where = ".".join(str(part) for part in item["loc"]) or "arguments"
            problems.append(f"{where}: {item['msg']}")
        return {"error": f"invalid arguments for {name}: " + "; ".join(problems)}
    return func(**args.model_dump())


def ask(model, messages, tools, read_timeout):
    """Send the chat (and the tool list, if any) to /api/chat. Return the reply's message."""
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,                  # one complete reply
        "options": {"temperature": 0},    # the likeliest tool choice, not variety
    }
    if tools:
        payload["tools"] = tools          # the descriptions the model may choose from
    response = requests.post(f"{OLLAMA_URL}/api/chat", json=payload,
                             timeout=(CONNECT_TIMEOUT, read_timeout))
    if not response.ok:
        try:
            reason = response.json().get("error", response.text)
        except ValueError:
            reason = response.text
        raise RuntimeError(f"Ollama answered HTTP {response.status_code}: {reason}")
    return response.json()["message"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer a weather question with a get_weather tool.")
    parser.add_argument("question", help="for example: 'Do I need an umbrella in Pune today?'")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model name exactly as `ollama list` shows it")
    parser.add_argument("--no-tools", action="store_true", help="send no tools, to compare the answer")
    parser.add_argument("--raw", action="store_true", help="also print each reply message as raw JSON")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds to wait for each reply (the read timeout); default 120")
    args = parser.parse_args()

    tools = [] if args.no_tools else [WEATHER_TOOL]
    tool_list = "1 tool: get_weather" if tools else "no tools"
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": args.question}]
    print(f"Question: {args.question}")

    for n in range(1, MAX_MODEL_CALLS + 1):
        print(f"[call {n}] sending {len(messages)} messages to {args.model} with {tool_list}")
        try:
            message = ask(args.model, messages, tools, args.timeout)
        except requests.exceptions.Timeout:
            print(f"Error: no reply from Ollama within {args.timeout:g} seconds. Try again, or raise --timeout.")
            return 1
        except requests.exceptions.ConnectionError:
            print(f"Error: cannot connect to Ollama at {OLLAMA_URL}.")
            print("Is the container running? In 01-ollama-setup run: docker compose up -d")
            return 1
        except RuntimeError as error:
            print(f"Error: {error}")
            return 1
        if args.raw:
            print(f"[call {n}] raw reply: {json.dumps(message, ensure_ascii=False)}")

        tool_calls = message.get("tool_calls") or []
        if not tool_calls:                               # no tool wanted: this is the final answer
            print(f"[call {n}] model answered with text")
            print(f"Answer: {(message.get('content') or '').strip()}")
            return 0

        # The model asked for one or more tools. Keep its request in the history first,
        # then add one "tool" message per call with what the function returned.
        messages.append(message)
        for call in tool_calls:
            name = (call.get("function") or {}).get("name") or "unknown"
            arguments = (call.get("function") or {}).get("arguments")
            print(f"[call {n}] model requested {name} with {json.dumps(arguments, ensure_ascii=False)}")
            result = run_tool_call(call)
            print(f"[call {n}] {name} returned {json.dumps(result, ensure_ascii=False)}")
            tool_message = {"role": "tool", "tool_name": name, "content": json.dumps(result)}
            if call.get("id"):
                tool_message["tool_call_id"] = call["id"]   # links the result to the request
            messages.append(tool_message)

    print(f"Error: the model still wanted a tool after {MAX_MODEL_CALLS} calls, so the script stopped.")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:                    # Ctrl+C while waiting for a reply
        print()
        sys.exit(130)
