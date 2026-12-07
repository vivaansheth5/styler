# Styler

A chatbot that finds fashion products when you just ask in plain words. It answers only from
78,684 Myntra listings collected in May 2023, keeps price and rating limits exactly, and shows the
products behind every answer.


## Live app on Streamlit Community Cloud

`streamlit_app.py` is the hosted version. It runs the same pipeline as the local app behind a Streamlit page.

- The `cloud/` folder holds the product vectors (all-MiniLM-L6-v2, 384 numbers each, stored as float16 in
  three files). They were made once on a laptop, so the hosted app does not have to embed 78,684 products
  every time it starts. Queries are still embedded live by all-MiniLM-L6-v2.
- On start the app loads those vectors for exact cosine search, then fills ChromaDB from them in the
  background, tests it against the product table and switches to it. The line under the title says which
  vector store is answering.
- The Gemini key is a Streamlit secret named `GEMINI_API_KEY`. It is not in this repository.
- `requirements.txt` is what the hosted app installs. For a local run use `requirements-local.txt`.

## Run it

### On a Mac: double-click

Open the Styler folder and double-click **Start Styler**. A Terminal window opens and does the rest:
it makes a private Python environment, installs the packages, builds the search index, runs the 25
test questions, and opens Styler in your browser.

- The first start takes about 10 minutes and needs internet. Later starts take a few seconds.
- If macOS asks whether Terminal may access the folder, click **Allow**.
- Keep the Terminal window open while you use Styler. Close it to stop Styler.
- Everything the window shows is also saved in `setup.log`.
- The packages, the search index and your Gemini key (about 1 GB together) are kept in
  `~/.cache/styler`, not in this folder. A Desktop or Documents folder is often synced to iCloud,
  which would upload them and can break the index. Deleting `~/.cache/styler` is safe: the next start
  rebuilds it.

Then click **Add Gemini key** at the top right of the page and follow the four steps there. The key
is tested with Google, saved on this computer, and used from the next question on. Without a key
Styler still answers, using its built-in writer.

Python 3.9 or newer has to be installed. If it is missing, the window says so and opens the
download page.

### By hand (Mac, Windows or Linux)

You need Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-local.txt

cp .env.example .env                 # Windows: copy .env.example .env
# open .env and paste your Gemini API key

python scripts/check_gemini.py       # optional: confirms which Gemini model your key can use
python scripts/build_index.py        # embeds the 78,684 products (a few minutes, once)
python run.py                        # then open http://127.0.0.1:8000
```

The product data (`data/products.csv.gz`) is included, so the raw Kaggle file is not needed to run.

**No key, or no internet?** Everything still works with built-in stand-ins:

```bash
pip install flask numpy pandas scikit-learn joblib requests
python scripts/build_index.py --offline      # about 20 seconds
python run.py
```

The page header always says what is loaded, and marks each stand-in.

| Part | Deck's choice | Stand-in when it is missing |
|---|---|---|
| Embeddings | all-MiniLM-L6-v2 (384 dimensions) | TF-IDF + LSA, 384 dimensions. Matches shared words, not meaning |
| Vector store | ChromaDB, persisted, cosine, `where` pre-filter | NumPy: the same filter evaluated exactly, then exact cosine search |
| Answers | Gemini at temperature 0.1 | Built-in writer: a fixed sentence pattern filled from the retrieved rows |

## What was run, and what was not

This project was built and tested in a sandbox with no package installs and no outside network.

- **Run and checked there:** the data preparation on the real 1.4 GB file, the constraint parser, the
  exact metadata filter, the three stand-ins above, the safeguards, the web app in a real browser,
  the 25-question evaluation, and 199 automated tests (`python -m pytest`).
- **Written from the current documentation but not run there:** loading all-MiniLM-L6-v2, ChromaDB,
  and live Gemini calls. The Gemini request/response handling is tested against a simulated API, and
  the ChromaDB wrapper against a small fake.

Because those three parts first run on your own machine, each one is checked there before it is
trusted, and each has a fallback:

- **all-MiniLM-L6-v2** must return 384 normalised numbers and put similar products closer than
  different ones. If it cannot be loaded, or stops part-way, the build uses the stand-in embedder.
- **ChromaDB** is asked seven filtered questions whose answers are known from the product table. If
  any product falls outside its filter, or too few come back, the build uses exact NumPy search.
  The exact search is always written next to ChromaDB, and at run time it answers any question on
  which ChromaDB errors or returns fewer products than the filter allows.
- **Gemini** is tried with the key before the key is saved. If the first model is closed to the key,
  Styler moves to the fallback models, and after those to whatever Flash model Google lists for the
  key. If Google cannot be reached, the built-in writer answers and says so under the answer.

`eval/results.md` records which parts the last evaluation ran with.

## How a question is answered

Build once: data (78,684 products) -> chunks (one product each) -> embeddings -> vector store with metadata.

Every question:

1. **User query.** Plain text.
2. **Extract constraints.** Regular expressions and word lists built from the data read out the
   product type, brand, who it is for, price limits, rating limit and discount
   (`styler/constraints.py`). "Under Rs 1,000" is `< 1000`; "up to Rs 1,000" is `<= 1000`;
   "good reviews" is `>= 4.0`.
3. **Metadata filter.** The limits become an exact `where` filter. If nothing fits, the answer is
   "No matching products". Limits are never relaxed; Styler says which limit emptied the result.
4. **Retrieve up to 5** inside the filter, by cosine similarity. Twenty candidates are fetched so
   that repeated listings of one product (same brand, name and colour) collapse to one.
5. **Relevance and support checks** (below).
6. **Grounded answer + sources.** The deck's final prompt: answer only from CONTEXT, cite an ID for
   every product, prices and ratings are May 2023 data, fixed refusal sentence.

A chunk looks like this, exactly as on the deck:

```
T-Shirts | Difference of Opinion | Men Solid Oversized Cotton | Mint Green (from URL) | Rs 532 | 4.1★ (5,300)
```

### Safeguards

- **Relevance check.** Questions about returns, delivery, payments, stock, sizes in stock, today's
  prices, or anything that is not a product search are declined by rule. A question with nothing
  concrete to filter on is also declined when its best similarity is below a cut-off. The cut-off is
  not hand-picked: `build_index.py` measures it on 30 shopping and 30 off-topic probe questions and
  stores it in `index/meta.json`, because similarity scores differ between embedding models.
- **Answer-support check.** Every product cited must be one that was retrieved, and every price,
  rating, percentage and brand in the draft must match a retrieved product or the shopper's own
  limits. A draft that fails is replaced by the built-in writer's answer.
- **Strict prompt, temperature 0.1.**

These lower the risk of unsupported answers. They cannot remove it.

### Where this build goes beyond the deck

Small additions made so the app behaves well in front of an audience. Each is visible in the
"How Styler found it" panel.

- The relevance check has the rule list above as well as the similarity score, so the demo's
  "return policy" question is declined the same way every time.
- "Cheapest", "most expensive", "most popular" and "highest rated" are honoured by sorting, since
  similarity cannot rank by price.
- When a question describes nothing beyond its limits ("kurtas under Rs 1,000 rated 4 stars or
  more"), every match is equally similar, so of the 200 nearest the five with the most ratings are
  shown.
- Colour is a preference, not a filter: colour matches are ranked first and a note says how many of
  the five are that colour.
- "For men / women / kids" and "at least 50% off" are also read as limits.
- A product type outside the 46 categories, or a brand that is not in the data, gets "No matching
  products" with the reason, instead of look-alikes.
- If Gemini is unreachable, rate-limited or refuses the model name, the built-in writer answers and
  the page says so.

## The data

`python scripts/prepare_data.py --csv <file>` reproduces every number on the deck's filtering slide
from the Kaggle file `myntra202305041052.csv` ("Myntra Products Dataset", ronakbokaria):

| Step | Rows |
|---|---|
| Raw listings (74.5% have no rating) | 1,060,213 |
| One row per product link (236,959 duplicates dropped) | 823,254 |
| Clothing and footwear, 46 categories | 418,566 |
| At least 10 ratings | 78,684 |

Also matching the deck: 5,496 brands; 404 categories (403 real ones plus one artefact from 50
malformed links); 8.5% of listed discounts do not match price and MRP, so discount is recalculated.

**The 46 categories are a reconstruction.** The deck gives the totals but not the list. Many
different 46-category sets produce exactly 418,566 and 78,684; `config/categories.txt` holds one of
them made only of clothing and footwear. If you have your original list, put it in that file, then
run `prepare_data.py` and `build_index.py` again.

Fields Styler can answer from: type, brand, name, colour (read from the link, found for 84% of
products), who it is for (from the link), price, MRP, discount, rating, number of ratings, link.
There is no size, stock, fabric or description column.

## Evaluation

```bash
python scripts/evaluate.py        # writes eval/results.md
```

`eval/testset.json` has 25 questions with the deck's make-up: 8 simple lookups, 6 price or rating
filters, 5 vague style questions and 6 unsupported ones. The deck does not list its own 25, so these
were written for this build.

Results from the sandbox, with the stand-ins (word-matching embeddings, built-in writer):

| Measure | Here, with stand-ins | Deck slide |
|---|---|---|
| Supported questions with a relevant product in the top 5 | 16 / 19 | 16 / 19 |
| Unsupported questions declined | 6 / 6 | 6 / 6 |
| Supported answers that showed sources | 16 / 19 | 19 / 19 |

The three misses are vague questions ("something to wear to a wedding") that word matching cannot
connect to any product, so they were declined. Run the script again with all-MiniLM-L6-v2 and Gemini
to get the numbers for the real stack; they may differ in either direction.

## Files

```
Start Styler.command       double-click on a Mac: sets up, builds the index, starts the app
run.py                     start the web app
config/categories.txt      the 46 kept categories
data/products.csv.gz       the 78,684 products (data/funnel.json has the counts)
scripts/prepare_data.py    raw Kaggle file -> data/
scripts/build_index.py     embeddings + vector store -> index/
scripts/ask.py             ask from the terminal (--trace shows each step)
scripts/check_gemini.py    test your API key
scripts/evaluate.py        the 25-question evaluation
scripts/check_env.py       used by Start Styler: can this Python run everything?
styler/dataprep.py         dedup, category filter, colour from link, discount fix
styler/constraints.py      step 2: limits from the question
styler/catalog.py          product table and the exact metadata filter
styler/embedders.py        all-MiniLM-L6-v2 and the offline stand-in
styler/stores.py           ChromaDB and the NumPy stand-in
styler/indexing.py         build once; relevance calibration
styler/guards.py           relevance and answer-support checks
styler/generators.py       Gemini (REST) and the built-in writer; the prompt
styler/pipeline.py         every question, start to finish
styler/server.py, web/     the page and its JSON API
tests/                     python -m pytest
```

## Troubleshooting

- **"No index found."** Run `python scripts/build_index.py`.
- **Gemini answers "not found" for gemini-2.5-flash.** Google restricts the 2.5 models to accounts
  that have used them before. Styler falls back to the models in `GEMINI_FALLBACK_MODELS` on its
  own; `python scripts/check_gemini.py` shows what your key can use.
- **The header shows a stand-in after installing the packages.** The index remembers how it was
  built. Run `python scripts/build_index.py` again.
- **Port in use.** Styler moves to the next free port and prints the address. To choose one:
  `python run.py --port 8080`.
- **macOS will not open Start Styler** ("cannot be opened" or "could not verify"). This happens when
  the folder was downloaded as a zip. Open System Settings > Privacy & Security, scroll to the
  message about Start Styler and click **Open Anyway**. Or open Terminal, type `bash ` (with the
  space), drag Start Styler into the window and press Return.
- **The first start ended with stand-ins.** `setup.log` says which part failed. ChromaDB does not yet
  work on every new Python version; installing Python 3.12 or 3.13 from python.org, deleting
  `~/.cache/styler/env-choice` and starting again lets Styler pick it up.
- **Start again from scratch.** Delete the `~/.cache/styler` folder (in Finder: Go > Go to Folder,
  type `~/.cache`). This also removes the saved Gemini key.

Prices and ratings are May 2023 dataset values, not current prices or stock. Styler is a student
project and is not affiliated with Myntra.
