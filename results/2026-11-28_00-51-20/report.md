# Moss Inference API: test results

Run on 2026-11-28 00:51. Done in 14 s, about $0.0014.
Times are measured from the computer running the tests, so they include its internet.

> These results were copied from the results page after the original report files were deleted by mistake. The numbers are unchanged. The log of every single request (`calls.jsonl`) could not be recovered.

| Question | Answer | What happened |
|---|---|---|
| Does it answer a simple question correctly? | ✅ Yes | It said 'Paris' in 269 ms |
| Is it as fast as promised (under 200 ms to the first word)? | ✅ Yes | Usually 151 ms to the first word (promise: under 200 ms) |
| Is Moss's own model faster than GPT, Claude and Gemini (all run through Moss)? | ✅ Yes | Fastest was moss/fastlane-1 (165 ms) |
| If you ask the same thing twice, does it reuse the answer? | ✅ Yes | 1st ask 163 ms, 2nd ask 158 ms. The 2nd was reused |
| Can it use a tool (here, a weather lookup)? | ✅ Yes | It asked for the tool, then used the result |
| When you make a mistake, does it give a clear error? | ✅ Yes | 3 of 3 mistakes got a clear error |
| Can it handle 10 questions at the same time? | ❌ No | 9 of 10 worked |
| Can it find answers in your own data (retrieval)? | ❌ No | With your data: 2 of 5 right. Without it: 0 of 5. Searching added no measurable time |

## Does it answer a simple question correctly?

**✅ Yes.** It said 'Paris' in 269 ms

- Whole answer: 277 ms, 99 tokens in, 2 out

## Is it as fast as promised (under 200 ms to the first word)?

**✅ Yes.** Usually 151 ms to the first word (promise: under 200 ms)

- All 10 times in ms: [105, 151, 174, 165, 143, 145, 157, 147, 150, 188] (the first includes connecting)
- Just reaching Moss and back, no AI: 36 ms. That part is the internet, not Moss.
- The cache was off, so every answer was made fresh.

## Is Moss's own model faster than GPT, Claude and Gemini (all run through Moss)?

**✅ Yes.** Fastest was moss/fastlane-1 (165 ms)

- moss/fastlane-1: usually 165 ms
- openai/gpt-6-luna: usually 858 ms
- anthropic/claude-haiku-5.5: usually 592 ms
- google/gemini-3.5-flash-lite: usually 566 ms

## If you ask the same thing twice, does it reuse the answer?

**✅ Yes.** 1st ask 163 ms, 2nd ask 158 ms. The 2nd was reused

- Input tokens: 107 then 0 (0 means reused, and free)

## Can it use a tool (here, a weather lookup)?

**✅ Yes.** It asked for the tool, then used the result

- Step 1: it asked for get_weather({"city": "Paris"})
- Step 2: we said 17 C; it said 'The temperature in Paris right now is **17°C**.'

## When you make a mistake, does it give a clear error?

**✅ Yes.** 3 of 3 mistakes got a clear error

- Wrong key: expected error 401, got 401. Message: Error code: 401 - The project credentials were rejected
- A model that doesn't exist: expected error 400, got 400. Message: Error code: 400 - Unknown model moss/not-a-real-model. Send model moss/fastlane-1, or a vendor model name with your own key in X-Moss-Provider-Key.
- An empty message list: expected error 400, got 400. Message: Error code: 400 - messages is required

## Can it handle 10 questions at the same time?

**❌ No.** 9 of 10 worked

- Usually 333 ms to the first word while busy
- Turned away as too busy (error 429): 1

## Can it find answers in your own data (retrieval)?

**❌ No.** With your data: 2 of 5 right. Without it: 0 of 5. Searching added no measurable time

- Cafe facts: already loaded from an earlier run
- What is the Wi-Fi password at Otterly Good Coffee? With data: right 'The Wi-Fi password at Otterly Good Coffee is otter-tea-42.'. Without: "I don't know."
- What time does Otterly Good Coffee close on weekdays? With data: WRONG ''. Without: ''
- How much does the Kelp Latte cost at Otterly Good Coffee? With data: WRONG ''. Without: ''
- With the Otter Card, which coffee is free? With data: WRONG ''. Without: ''
- What is the name of the dog of the week at Otterly Good Coffee? With data: right 'The dog of the week at Otterly Good Coffee is a corgi named Biscuit.'. Without: ''
- Not in the data (croissants?): it said ''. Honest, or made up?
- First word: usually 140 ms with searching, 149 ms without

## Why tests 7 and 8 said No

Moss turned away 9 requests in this run with error 429, "too many requests per minute": 1 in test 7 and 8 in test 8. The run sent about 50 requests in 14 seconds. The empty answers (`''`) in test 8 are those refused requests, not wrong answers. Every question that got through was answered correctly. The tests now wait and retry when this happens.
