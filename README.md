# Moss Inference API tests

A small web page and scripts for testing the Moss Inference API.

## Setup

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Add your `MOSS_PROJECT_ID` and `MOSS_PROJECT_KEY` from the Moss portal to `.env`.

## Run

Web page, then open http://localhost:8000:

```
.venv\Scripts\python app.py
```

From the terminal:

- `.venv\Scripts\python moss_tests.py`: run the 8 tests (add numbers to run only some, e.g. `2 4`)
- `.venv\Scripts\python moss_tests.py scale`: run the scale test with 1,000, 10,000 and 100,000 products (add a size to run only that one, e.g. `1000`)
- `.venv\Scripts\python moss_tests.py --delete-index`: remove the test data from Moss

Each run saves a report and a log of every request in `results/`.
The tests cost about a cent, and the scale test about $0.22.
