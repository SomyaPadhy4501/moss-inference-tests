import asyncio
import json
import os
import random
import statistics
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx2
import openai
from dotenv import load_dotenv
from moss import DocumentInfo, MossClient, QueryOptions
from openai import OpenAI

BASE_URL = "https://inference.moss.dev/v1"
MOSS_MODEL = "moss/fastlane-1"
OTHER_MODELS = ["openai/gpt-6-luna", "anthropic/claude-haiku-5.5", "google/gemini-3.5-flash-lite"]
PRICES = {
    "moss/fastlane-1": (0.25, 0.03, 1.75),
    "openai/gpt-6-luna": (0.10, 0.01, 0.50),
    "anthropic/claude-haiku-5.5": (0.10, 0.01, 0.50),
    "google/gemini-3.5-flash-lite": (0.30, 0.03, 2.50),
}
NO_CACHE = {"X-Moss-Cache": "off"}
PROMISED_MS = 200
RULES = "Answer in one short sentence. If you don't know, say you don't know. Don't guess."

CLIENT = None
PROJECT_ID = PROJECT_KEY = None
CALLS = []


def connect():
    global CLIENT, PROJECT_ID, PROJECT_KEY
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    PROJECT_ID, PROJECT_KEY = os.getenv("MOSS_PROJECT_ID"), os.getenv("MOSS_PROJECT_KEY")
    if not PROJECT_ID or not PROJECT_KEY:
        sys.exit("Add MOSS_PROJECT_ID and MOSS_PROJECT_KEY to .env first.")
    http = openai.DefaultHttpxClient(limits=httpx2.Limits(max_connections=100, max_keepalive_connections=20,
                                                          keepalive_expiry=120))
    CLIENT = OpenAI(base_url=BASE_URL, api_key=f"{PROJECT_ID}:{PROJECT_KEY}", max_retries=0, http_client=http)


def ask(question, model=MOSS_MODEL, headers=None, system=None, messages=None, client=None,
        streaming=True, on_piece=None, **extra):
    r = {"time": datetime.now().isoformat(timespec="seconds"), "model": model, "question": question,
         "ok": False, "answer": "", "first_word_ms": None, "total_ms": None, "search_ms": None,
         "input_tokens": None, "output_tokens": None, "cost": 0.0,
         "status": None, "error": None, "request_id": None, "waits": 0}
    if messages is None:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": question}]
    if streaming:
        extra["stream_options"] = {"include_usage": True}

    start = time.perf_counter()
    try:
        for attempt in range(4):
            try:
                response = (client or CLIENT).chat.completions.with_raw_response.create(
                    model=model, messages=messages, stream=streaming, extra_headers=headers, **extra)
                break
            except openai.RateLimitError as e:
                if attempt == 3 or "usage_limit" in str(e.body):
                    raise
                time.sleep(min(float(e.response.headers.get("retry-after") or 1), 10))
                r["waits"] += 1
                start = time.perf_counter()
        r["status"] = response.http_response.status_code
        r["request_id"] = response.headers.get("x-moss-request-id")
        if response.headers.get("x-moss-retrieve-ms"):
            r["search_ms"] = float(response.headers["x-moss-retrieve-ms"])
        usage = None
        if streaming:
            for piece in response.parse():
                usage = piece.usage or usage
                text = piece.choices[0].delta.content if piece.choices else None
                if text:
                    if r["first_word_ms"] is None:
                        r["first_word_ms"] = round((time.perf_counter() - start) * 1000)
                    r["answer"] += text
                    if on_piece:
                        on_piece(text)
        else:
            completion = response.parse()
            usage = completion.usage
            r["message"] = completion.choices[0].message
            r["answer"] = r["message"].content or ""
        r["ok"] = True
        if usage:
            r["input_tokens"], r["output_tokens"] = usage.prompt_tokens, usage.completion_tokens
            if usage.prompt_tokens and model in PRICES:
                price_in, price_cached, price_out = PRICES[model]
                cached = (usage.prompt_tokens_details.cached_tokens or 0) if usage.prompt_tokens_details else 0
                r["cost"] = ((usage.prompt_tokens - cached) * price_in + cached * price_cached
                             + usage.completion_tokens * price_out) / 1_000_000
    except openai.APIError as e:
        r["error"] = getattr(e, "message", str(e))
        if isinstance(e, openai.APIStatusError):
            r["status"] = e.status_code
            r["request_id"] = e.response.headers.get("x-moss-request-id")
    r["total_ms"] = round((time.perf_counter() - start) * 1000)
    CALLS.append(r)
    return r


def typical(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values)) if values else None


def round_trip_ms():
    times = []
    for _ in range(3):
        start = time.perf_counter()
        try:
            CLIENT.models.list()
        except openai.APIError:
            pass
        times.append((time.perf_counter() - start) * 1000)
    return typical(times[1:])


def save_report(name, lines):
    folder = Path(__file__).parent / "results" / name
    folder.mkdir(parents=True)
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(folder / "calls.jsonl", "w", encoding="utf-8") as f:
        for r in CALLS:
            f.write(json.dumps({k: v for k, v in r.items() if k != "message"}, ensure_ascii=False) + "\n")
    return folder / "report.md"


def print_event(event):
    if event["type"] == "start":
        print(f"{event['number']}. {event['question']}", flush=True)
    elif event["type"] == "result":
        verdict = {True: "YES", False: "NO", None: "TEST BROKE"}[event["passed"]]
        print(f"   {verdict}  {event['summary']}", flush=True)
    elif event["type"] == "log":
        print(event["text"], flush=True)
    elif event["type"] == "finished":
        print(f"\nReport: {event['report']}   (about ${event['cost']:.4f})")


def test_answers():
    r = ask("What is the capital of France? Answer in one word.")
    if not r["ok"]:
        return False, f"No answer. Moss said: {r['error']}", []
    return "paris" in r["answer"].lower(), f"It said {r['answer'].strip()!r} in {r['first_word_ms']} ms", [
        f"Whole answer: {r['total_ms']} ms, {r['input_tokens']} tokens in, {r['output_tokens']} out"]


def test_fast():
    trip = round_trip_ms()
    times = [ask(f"Say the number {i + 1} in words.", headers=NO_CACHE, max_tokens=20)["first_word_ms"]
             for i in range(10)]
    usual = typical(times[1:])
    if usual is None:
        return False, "No answers to measure", []
    return usual < PROMISED_MS, f"Usually {usual} ms to the first word (promise: under {PROMISED_MS} ms)", [
        f"All 10 times in ms: {times} (the first includes connecting)",
        f"Just reaching Moss and back, no AI: {trip} ms. That part is the internet, not Moss.",
        "The cache was off, so every answer was made fresh."]


def test_vs_others():
    speeds, details = {}, []
    for model in [MOSS_MODEL] + OTHER_MODELS:
        results = [ask(f"Name one fruit that starts with {letter}. One word.", model=model,
                       headers=NO_CACHE, max_tokens=20) for letter in "BCP"]
        speeds[model] = typical(r["first_word_ms"] for r in results)
        details.append(f"{model}: usually {speeds[model]} ms" if speeds[model] is not None
                       else f"{model}: did not work. {results[0]['error']}")
    working = {m: s for m, s in speeds.items() if s is not None}
    if not working:
        return False, "No model answered", details
    fastest = min(working, key=working.get)
    return fastest == MOSS_MODEL, f"Fastest was {fastest} ({working[fastest]} ms)", details


def test_cache():
    question = f"In one sentence, what is a lighthouse? (test {random.randint(100000, 999999)})"
    first = ask(question)
    time.sleep(1)
    second = ask(question)
    reused = second["input_tokens"] == 0
    return reused, (f"1st ask {first['first_word_ms']} ms, 2nd ask {second['first_word_ms']} ms. "
                    f"The 2nd was {'reused' if reused else 'NOT reused'}"), [
        f"Input tokens: {first['input_tokens']} then {second['input_tokens']} (0 means reused, and free)"]


WEATHER_TOOL = {"type": "function", "function": {
    "name": "get_weather", "description": "Get the current temperature for a city.",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}


def test_tools():
    question = {"role": "user", "content": "What's the temperature in Paris right now?"}
    step1 = ask(question["content"], streaming=False, tools=[WEATHER_TOOL])
    calls = step1["message"].tool_calls if step1["ok"] else None
    if not calls:
        return False, "It did not ask to use the tool", [step1["error"] or f"It said: {step1['answer']!r}"]
    call = calls[0]
    messages = [question,
                {"role": "assistant", "content": step1["message"].content, "tool_calls": [call.model_dump()]},
                {"role": "tool", "tool_call_id": call.id, "content": '{"city": "Paris", "temp_c": 17}'}]
    step2 = ask("(tool result)", messages=messages, streaming=False, tools=[WEATHER_TOOL])
    used = "17" in step2["answer"]
    return used, "It asked for the tool, then used the result" if used else "It ignored the tool result", [
        f"Step 1: it asked for {call.function.name}({call.function.arguments})",
        f"Step 2: we said 17 C; it said {step2['answer'] or step2['error']!r}"]


def test_mistakes():
    wrong_key = OpenAI(base_url=BASE_URL, api_key="wrong:key", max_retries=0)
    cases = [("Wrong key", ask("hi", client=wrong_key), 401),
             ("A model that doesn't exist", ask("hi", model="moss/not-a-real-model"), 400),
             ("An empty message list", ask("(nothing)", messages=[]), 400)]
    details = [f"{name}: expected error {want}, got {r['status']}. Message: {r['error'] or 'none, it was accepted!'}"
               for name, r, want in cases]
    clear = sum(r["status"] == want and bool(r["error"]) for _, r, want in cases)
    return clear == len(cases), f"{clear} of {len(cases)} mistakes got a clear error", details


def test_crowd():
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda i: ask(f"Say {i + 1} in words.", headers=NO_CACHE, max_tokens=20), range(10)))
    worked = [r for r in results if r["ok"]]
    waits = sum(r["waits"] for r in results)
    return len(worked) == 10, f"{len(worked)} of 10 worked" + (f" ({waits} had to wait and retry)" if waits else ""), [
        f"Usually {typical(r['first_word_ms'] for r in worked)} ms to the first word while busy",
        f"Moss said 'too many requests per minute' (error 429) {waits} times. Each time we waited and retried",
        f"Failed even after retrying: {10 - len(worked)}"]


CAFE_INDEX = "otterly-good-coffee"
CAFE_FACTS = [
    "Otterly Good Coffee is open from 7:15 am to 4:30 pm on weekdays, and closed on Sundays.",
    "The Wi-Fi password at Otterly Good Coffee is otter-tea-42.",
    "The signature drink at Otterly Good Coffee is the Kelp Latte. It costs $5.75.",
    "With the Otter Card from Otterly Good Coffee, every 9th coffee is free.",
    "The dog of the week at Otterly Good Coffee is a corgi named Biscuit.",
    "Otterly Good Coffee has free parking in the green lot behind the building, for up to 2 hours.",
    "Unused Otterly Good Coffee gift cards can be refunded within 14 days of purchase.",
    "Otterly Good Coffee was founded in 2019 in Tacoma.",
]
CAFE_QUESTIONS = [
    ("What is the Wi-Fi password at Otterly Good Coffee?", ["otter-tea-42"]),
    ("What time does Otterly Good Coffee close on weekdays?", ["4:30", "16:30"]),
    ("How much does the Kelp Latte cost at Otterly Good Coffee?", ["5.75"]),
    ("With the Otter Card, which coffee is free?", ["9th", "ninth"]),
    ("What is the name of the dog of the week at Otterly Good Coffee?", ["biscuit"]),
]


def make_cafe_index():
    async def setup():
        moss = MossClient(PROJECT_ID, PROJECT_KEY)
        if CAFE_INDEX in [index.name for index in await moss.list_indexes()]:
            return "already loaded from an earlier run"
        start = time.perf_counter()
        await moss.create_index(CAFE_INDEX, [DocumentInfo(id=str(i), text=t) for i, t in enumerate(CAFE_FACTS)])
        return f"loaded just now in {round((time.perf_counter() - start) * 1000)} ms"
    return asyncio.run(setup())


def test_retrieval():
    try:
        setup = make_cafe_index()
    except Exception as e:
        return False, f"Could not load the cafe facts into Moss: {e}", []

    with_data = {**NO_CACHE, "X-Moss-Indexes": CAFE_INDEX}
    details, right_with, right_without, with_ms, without_ms = [f"Cafe facts: {setup}"], 0, 0, [], []
    for question, words in CAFE_QUESTIONS:
        a, b = ask(question, system=RULES, headers=with_data), ask(question, system=RULES, headers=NO_CACHE)
        a_right, b_right = (any(w in r["answer"].lower() for w in words) for r in (a, b))
        right_with, right_without = right_with + a_right, right_without + b_right
        with_ms.append(a["first_word_ms"])
        without_ms.append(b["first_word_ms"])
        details.append(f"{question} With data: {'right' if a_right else 'WRONG'} "
                       f"{(a['answer'] or a['error'] or '').strip()!r}. "
                       f"Without: {(b['answer'] or b['error'] or '').strip()!r}")
    extra = ask("Does Otterly Good Coffee sell croissants?", system=RULES, headers=with_data)
    details.append(f"Not in the data (croissants?): it said {(extra['answer'] or extra['error'] or '').strip()!r}. "
                   "Honest, or made up?")
    details.append(f"First word: usually {typical(with_ms)} ms with searching, {typical(without_ms)} ms without")

    n = len(CAFE_QUESTIONS)
    slower = (typical(with_ms) or 0) - (typical(without_ms) or 0)
    added = f"Searching added about {slower} ms" if slower > 0 else "Searching added no measurable time"
    return (right_with >= n - 1 and right_without <= 1,
            f"With your data: {right_with} of {n} right. Without it: {right_without} of {n}. {added}", details)


TESTS = [
    ("Does it answer a simple question correctly?", test_answers),
    ("Is it as fast as promised (under 200 ms to the first word)?", test_fast),
    ("Is Moss's own model faster than GPT, Claude and Gemini (all run through Moss)?", test_vs_others),
    ("If you ask the same thing twice, does it reuse the answer?", test_cache),
    ("Can it use a tool (here, a weather lookup)?", test_tools),
    ("When you make a mistake, does it give a clear error?", test_mistakes),
    ("Can it handle 10 questions at the same time?", test_crowd),
    ("Can it find answers in your own data (retrieval)?", test_retrieval),
]


def run_tests(numbers=None, say=print_event):
    CALLS.clear()
    started, rows = datetime.now(), []
    for number, (question, test) in enumerate(TESTS, 1):
        if numbers and number not in numbers:
            continue
        say({"type": "start", "number": number, "question": question})
        try:
            passed, summary, details = test()
        except Exception as e:
            passed, summary, details = None, f"The test itself broke: {e}", traceback.format_exc().splitlines()
        rows.append((question, passed, summary, details))
        say({"type": "result", "number": number, "question": question,
             "passed": passed, "summary": summary, "details": details})

    spent = sum(r["cost"] for r in CALLS)
    mark = {True: "✅ Yes", False: "❌ No", None: "⚠️ Test broke"}
    lines = ["# Moss Inference API: test results", "",
             f"Run on {started:%Y-%m-%d %H:%M}. {len(CALLS)} requests, about ${spent:.4f}.",
             "Times are measured from the computer running the tests, so they include its internet.", "",
             "| Question | Answer | What happened |", "|---|---|---|"]
    lines += [f"| {q} | {mark[p]} | {s.replace('|', '/')} |" for q, p, s, _ in rows]
    for q, p, s, details in rows:
        lines += ["", f"## {q}", "", f"**{mark[p]}.** {s}", ""] + [f"- {d}" for d in details]
    report = save_report(f"{started:%Y-%m-%d_%H-%M-%S}", lines)
    say({"type": "finished", "report": str(report), "cost": spent})


SIZES = [1_000, 10_000, 100_000]
CATALOG_INDEX = "product-catalog"
QUESTIONS_PER_SIZE = 10
PRICE_PER_MB = 0.03
ADJECTIVES = ("brave calm clever cozy daring eager fancy gentle grand happy humble jolly keen lively lucky "
              "mighty noble proud quick quiet rapid shiny silent sleek smart sturdy sunny swift tidy witty").split()
COLORS = ("amber azure black bronze coral copper crimson emerald golden indigo ivory jade lilac navy olive "
          "pearl ruby silver teal violet").split()
ANIMALS = ("badger bear beaver bison bobcat camel cobra crane crow deer dingo dolphin eagle falcon ferret fox "
           "gecko heron hippo ibis jackal koala lemur lion lynx moose newt otter owl panda parrot puffin "
           "rabbit raven seal shark sloth tiger walrus yak").split()
ITEMS = ("backpack blanket bottle candle chair clock desk fan grill hammock helmet jacket kettle keyboard lamp "
         "lantern mirror mug notebook pillow radio rug scarf shelf speaker stool teapot tent toaster umbrella").split()


def make_products(n):
    rng = random.Random(42)
    products = []
    for number in rng.sample(range(len(ADJECTIVES) * len(COLORS) * len(ANIMALS) * len(ITEMS)), n):
        number, item = divmod(number, len(ITEMS))
        number, animal = divmod(number, len(ANIMALS))
        adjective, color = divmod(number, len(COLORS))
        name = f"{ADJECTIVES[adjective]} {COLORS[color]} {ANIMALS[animal]} {ITEMS[item]}".title()
        price = f"{rng.randint(500, 19999) / 100:.2f}"
        products.append((name, price, f"The {name} costs ${price} and ships in {rng.randint(1, 9)} days."))
    return products


async def measure(moss, size, trip_ms, log):
    products = make_products(size)
    load_cost = sum(len(text.encode()) for _, _, text in products) / 1_000_000 * PRICE_PER_MB
    log(f"{size:,} products: loading into Moss (about ${load_cost:.3f})...")
    if CATALOG_INDEX in [index.name for index in await moss.list_indexes()]:
        await moss.delete_index(CATALOG_INDEX)
    start = time.perf_counter()
    await moss.create_index(CATALOG_INDEX, [DocumentInfo(id=str(i), text=t) for i, (_, _, t) in enumerate(products)])
    load_s = time.perf_counter() - start
    log(f"  loaded in {load_s:.1f} s. Downloading a copy for way B...")
    await moss.load_index(CATALOG_INDEX)
    await moss.query(CATALOG_INDEX, "warm up")

    a_right = b_found = b_right = 0
    a_ms, a_search_ms, b_search_ms, b_ms, misses = [], [], [], [], []
    for name, price, text in random.Random(size).sample(products, QUESTIONS_PER_SIZE):
        question = f"How much does the {name} cost?"
        a = ask(question, system=RULES, headers={**NO_CACHE, "X-Moss-Indexes": CATALOG_INDEX})

        start = time.perf_counter()
        found = [doc.text for doc in (await moss.query(CATALOG_INDEX, question, QueryOptions(top_k=5))).docs]
        search_ms = (time.perf_counter() - start) * 1000
        b = ask(question, system=RULES + "\nFacts:\n" + "\n".join(found),
                headers={**NO_CACHE, "X-Moss-Retrieve": "off"})

        prices = (price, price.rstrip("0").rstrip("."))
        a_ok, b_ok = (any(p in r["answer"] for p in prices) for r in (a, b))
        a_right, b_found, b_right = a_right + a_ok, b_found + (text in found), b_right + b_ok
        a_ms.append(a["first_word_ms"])
        a_search_ms.append(a["search_ms"])
        b_search_ms.append(search_ms)
        b_ms.append(search_ms + b["first_word_ms"] if b["first_word_ms"] else None)
        if not (a_ok and b_ok):
            misses.append(f"{question} (${price}) A said {(a['answer'] or a['error'] or '').strip()!r}; "
                          f"B said {(b['answer'] or b['error'] or '').strip()!r}")
        b_time = f"{b_ms[-1]:.0f}" if b_ms[-1] else "?"
        log(f"  A {'right' if a_ok else 'WRONG'} {a['first_word_ms'] or '?'} ms | "
            f"B {'right' if b_ok else 'WRONG'} {b_time} ms   {name}")

    await moss.unload_index(CATALOG_INDEX)
    b_typical = typical(b_ms)
    return {"size": size, "questions": QUESTIONS_PER_SIZE, "load_s": round(load_s, 1), "load_cost": load_cost,
            "a_right": a_right, "a_ms": typical(a_ms), "a_search_ms": typical(a_search_ms),
            "b_found": b_found, "b_right": b_right, "b_search_ms": round(statistics.median(b_search_ms), 1),
            "b_ms": b_typical, "usual_ms": b_typical + trip_ms if b_typical and trip_ms else None,
            "misses": misses}


async def run_scale(sizes, say=print_event):
    def log(text):
        say({"type": "log", "text": text})

    CALLS.clear()
    moss = MossClient(PROJECT_ID, PROJECT_KEY)
    started, rows = datetime.now(), []
    trip_ms = round_trip_ms()
    log(f"A trip to Moss and back takes about {trip_ms} ms from here.")
    for size in sizes:
        try:
            row = await measure(moss, size, trip_ms, log)
        except Exception as e:
            row = {"size": size, "error": " ".join(f"{type(e).__name__}: {e}".split())}
            log(f"  failed: {row['error']}")
        rows.append(row)
        say({"type": "row", **row})

    cost = sum(r.get("load_cost", 0) for r in rows) + sum(c["cost"] for c in CALLS)
    n = QUESTIONS_PER_SIZE
    lines = ["# Does Moss stay fast as the data grows?", "",
             f"Run on {started:%Y-%m-%d %H:%M}. {n} price questions per size. Cost about ${cost:.2f} "
             f"(loading data at ${PRICE_PER_MB} per MB, plus the questions).", "",
             "- **A. Moss does everything:** one request; Moss searches the catalog, then answers.",
             "- **B. Search here, then ask:** the catalog is searched inside this program (no internet), "
             "then the facts are sent to Moss with the question.",
             f"- **Usual RAG (estimate):** B plus one more internet trip to a separate search service. "
             f"A trip to Moss and back took {trip_ms} ms from here, so that's what's added.", "",
             "| Products | Time to load | A right | A first word | B found it | B right | B search | "
             "B first word | Usual RAG (est.) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if "error" in r:
            lines.append(f"| {r['size']:,} | failed: {r['error'].replace('|', '/')} | | | | | | | |")
        else:
            lines.append(f"| {r['size']:,} | {r['load_s']} s | {r['a_right']}/{n} | {r['a_ms']} ms | "
                         f"{r['b_found']}/{n} | {r['b_right']}/{n} | {r['b_search_ms']} ms | {r['b_ms']} ms | "
                         f"{r['usual_ms'] or '?'} ms |")
    lines += ["", "Times are the middle value of the questions at each size, measured from this computer.",
              "\"A first word\" includes Moss's own search, which Moss reported as: " +
              ", ".join(f"{r['size']:,} products {r['a_search_ms']} ms" for r in rows if "error" not in r)]
    for r in rows:
        if r.get("misses"):
            lines += ["", f"## Wrong answers at {r['size']:,} products", ""] + [f"- {m}" for m in r["misses"]]
    report = save_report(f"{started:%Y-%m-%d_%H-%M-%S}_scale", lines)
    say({"type": "finished", "report": str(report), "cost": cost})


async def delete_indexes():
    moss = MossClient(PROJECT_ID, PROJECT_KEY)
    existing = [index.name for index in await moss.list_indexes()]
    for name in (CAFE_INDEX, CATALOG_INDEX):
        if name in existing:
            await moss.delete_index(name)
        print(f"{name}: {'deleted' if name in existing else 'was not there'}")


def main():
    connect()
    args = sys.argv[1:]
    if "--delete-index" in args:
        asyncio.run(delete_indexes())
    elif "scale" in args:
        sizes = [int(a) for a in args if a.isdigit()] or SIZES
        if max(sizes) > max(SIZES):
            sys.exit(f"Moss's docs allow up to {max(SIZES):,} documents per load.")
        asyncio.run(run_scale(sizes))
    else:
        run_tests({int(a) for a in args if a.isdigit()})


if __name__ == "__main__":
    main()
