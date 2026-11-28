# Does Moss stay fast as the data grows?

Run on 2026-11-28 00:51. 10 price questions per size. Done in 274 s, cost about $0.22 (loading data at $0.03 per MB, plus the questions).

> These results were copied from the results page after the original report files were deleted by mistake. The numbers are unchanged. The log of every single request (`calls.jsonl`) could not be recovered.

- **A. Moss does everything:** one request; Moss searches the catalog, then answers.
- **B. Search here, then ask:** the catalog is searched inside this program (no internet), then the facts are sent to Moss with the question.
- **Usual RAG (estimate):** B plus one more internet trip to a separate search service. A trip to Moss and back took 38 ms from here, so that's what's added.

| Products | Time to load | A right | A first word | B found it | B right | B search | B first word | Usual RAG (est.) |
|---|---|---|---|---|---|---|---|---|
| 1,000 | 8.2 s | 10/10 | 218 ms | 10/10 | 10/10 | 4.9 ms | 163 ms | 201 ms |
| 10,000 | 25 s | 0/10 | 210 ms | 10/10 | 9/10 | 5.1 ms | 175 ms | 213 ms |
| 100,000 | 207.1 s | 10/10 | 228 ms | 10/10 | 10/10 | 11 ms | 172 ms | 210 ms |

Times are the middle value of the questions at each size, measured from this computer.
"A first word" includes Moss's own search, which Moss reported as: 1,000 products 10 ms, 10,000 products 10 ms, 100,000 products 12 ms

## Wrong answers at 10,000 products

- How much does the Jolly Lilac Heron Tent cost? ($17.17) A said 'I do not know.'; B said 'The Jolly Lilac Heron Tent costs $17.17.'
- How much does the Shiny Pearl Shark Hammock cost? ($161.62) A said "I don't know."; B said 'The Shiny Pearl Shark Hammock costs $161.62.'
- How much does the Clever Bronze Shark Fan cost? ($48.97) A said 'The Clever Bronze Shark Fan costs $117.17.'; B said 'The Clever Bronze Shark Fan costs $48.97.'
- How much does the Witty Amber Koala Keyboard cost? ($101.41) A said "I don't know."; B said 'The Witty Amber Koala Keyboard costs $101.41.'
- How much does the Jolly Golden Sloth Backpack cost? ($27.88) A said 'The Jolly Golden Sloth Backpack costs $25.67.'; B said 'The Jolly Golden Sloth Backpack costs $27.88.'
- How much does the Sunny Emerald Koala Scarf cost? ($13.51) A said 'The Sunny Emerald Koala Scarf costs $5.84.'; B said 'The Sunny Emerald Koala Scarf costs $13.51.'
- How much does the Fancy Ivory Parrot Jacket cost? ($21.05) A said 'I do not know.'; B said 'The Fancy Ivory Parrot Jacket costs $21.05.'
- How much does the Sleek Pearl Bobcat Candle cost? ($170.91) A said "I don't know."; B said 'The Sleek Pearl Bobcat Candle costs $170.91.'
- How much does the Noble Black Rabbit Radio cost? ($96.37) A said "I don't know the cost of the Noble Black Rabbit Radio."; B said 'The Noble Black Rabbit Radio costs $96.37.'
- How much does the Smart Silver Shark Mug cost? ($198.36) A said "I don't know."; B said 'Error code: 429 - Rate limit reached for project [project id hidden]: too many requests per minute. Please try again in 1s.'

## Why A got 0/10 at 10,000 products

Before loading 10,000 products, the test deleted the 1,000-product catalog and created the new one under the same name. Checking Moss's wrong answers against the old catalog:

| Product | Real price | In the old 1,000 list? | Old price | Moss said |
|---|---|---|---|---|
| Jolly Lilac Heron Tent | $17.17 | no | - | I do not know. |
| Shiny Pearl Shark Hammock | $161.62 | no | - | I don't know. |
| Clever Bronze Shark Fan | $48.97 | yes | $117.17 | The Clever Bronze Shark Fan costs $117.17. |
| Witty Amber Koala Keyboard | $101.41 | no | - | I don't know. |
| Jolly Golden Sloth Backpack | $27.88 | yes | $25.67 | The Jolly Golden Sloth Backpack costs $25.67. |
| Sunny Emerald Koala Scarf | $13.51 | yes | $5.84 | The Sunny Emerald Koala Scarf costs $5.84. |
| Fancy Ivory Parrot Jacket | $21.05 | no | - | I do not know. |
| Sleek Pearl Bobcat Candle | $170.91 | no | - | I don't know. |
| Noble Black Rabbit Radio | $96.37 | no | - | I don't know the cost of the Noble Black Rabbit Radio. |
| Smart Silver Shark Mug | $198.36 | no | - | I don't know. |

The 3 products that were also in the old list got their **old** price, to the cent. The 7 that were only in the new list got "I don't know". So Moss's one-request search was still reading the deleted 1,000-product copy, while the same data searched with Moss's own library (way B) found every product. At 100,000 products the first question took 4.6 s and every answer was right again.

## Every question

```
A trip to Moss and back takes about 38 ms from here.
1,000 products: loading into Moss (about $0.002)...
  loaded in 8.2 s. Downloading a copy for way B...
  A right 940 ms | B right 161 ms   Rapid Crimson Beaver Scarf
  A right 213 ms | B right 162 ms   Witty Black Puffin Backpack
  A right 216 ms | B right 163 ms   Sturdy Silver Crow Chair
  A right 203 ms | B right 182 ms   Quiet Amber Koala Jacket
  A right 207 ms | B right 158 ms   Clever Silver Raven Keyboard
  A right 228 ms | B right 180 ms   Clever Coral Fox Mirror
  A right 227 ms | B right 166 ms   Daring Emerald Ferret Mug
  A right 221 ms | B right 158 ms   Cozy Indigo Owl Tent
  A right 269 ms | B right 165 ms   Silent Copper Camel Backpack
  A right 204 ms | B right 162 ms   Fancy Navy Lemur Candle
10,000 products: loading into Moss (about $0.019)...
  loaded in 25.0 s. Downloading a copy for way B...
  A WRONG 277 ms | B right 169 ms   Jolly Lilac Heron Tent
  A WRONG 239 ms | B right 175 ms   Shiny Pearl Shark Hammock
  A WRONG 204 ms | B right 181 ms   Clever Bronze Shark Fan
  A WRONG 187 ms | B right 184 ms   Witty Amber Koala Keyboard
  A WRONG 199 ms | B right 172 ms   Jolly Golden Sloth Backpack
  A WRONG 190 ms | B right 182 ms   Sunny Emerald Koala Scarf
  A WRONG 221 ms | B right 185 ms   Fancy Ivory Parrot Jacket
  A WRONG 215 ms | B right 155 ms   Sleek Pearl Bobcat Candle
  A WRONG 202 ms | B right 165 ms   Noble Black Rabbit Radio
  A WRONG 277 ms | B WRONG ? ms   Smart Silver Shark Mug
100,000 products: loading into Moss (about $0.188)...
  loaded in 207.1 s. Downloading a copy for way B...
  A right 4566 ms | B right 258 ms   Calm Violet Sloth Pillow
  A right 226 ms | B right 184 ms   Swift Indigo Yak Radio
  A right 235 ms | B right 166 ms   Cozy Teal Otter Keyboard
  A right 213 ms | B right 169 ms   Sleek Ivory Puffin Pillow
  A right 226 ms | B right 174 ms   Clever Coral Crow Chair
  A right 247 ms | B right 158 ms   Cozy Black Eagle Candle
  A right 239 ms | B right 157 ms   Keen Bronze Tiger Blanket
  A right 218 ms | B right 184 ms   Witty Azure Ferret Notebook
  A right 195 ms | B right 168 ms   Fancy Crimson Cobra Keyboard
  A right 229 ms | B right 262 ms   Keen Golden Lion Desk
```
