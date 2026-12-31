# UK Collision Data Dashboard

An interactive Shiny for Python dashboard for exploring UK road-safety data. It turns 48,201 collision records from the first half of 2025 into maps, headline indicators, filtered comparisons, and risk-focused visualisations.

## Live dashboard

**[Explore the deployed dashboard](https://019de9c2-b858-502c-496c-abe2e98ca1cd.share.connect.posit.cloud/)**

## What you can explore

- Headline collision, casualty, and vehicle indicators
- Geographic collision and cluster maps
- Severity, time-of-day, weekday, road type, weather, light, and surface-condition patterns
- Urban/rural, speed-limit, weekend, and high-risk comparisons
- An "Ask the data" tab that answers questions in plain English (runs locally)
- Interactive filters for date, hour, severity, road type, weather, road condition, lighting, and area type

## Ask the data

Type a question such as "Which day has the most fatal collisions?" and get an answer worked out from the dataset. This tab runs on your own computer with a free Gemini key. It is not on the live dashboard, because [Google's terms](https://ai.google.dev/gemini-api/terms) do not allow the free version in apps offered to people in the EU, UK or Switzerland.

1. The question goes to Gemini, Google's AI model, with a description of three counting functions.
2. Gemini chooses a function and its filters. It never sees the data file and never runs code.
3. `ask_data.py` checks the choice, counts with pandas and sends the numbers back.
4. Gemini writes a short answer. The page also shows what was counted and the numbers, so you can check it.

| Risk | What the project does |
| --- | --- |
| The model makes up a number | It is told to take every number from the functions, and the real counts are shown under the answer |
| A misspelt filter gives a false 0 | Unknown columns and values are errors, which the model can correct |
| The question cannot be answered from this data | The model is told what the data lacks, and 5 of the 25 test questions check this |
| Someone uses up the allowance | Questions are limited to 300 characters, 5 steps and 50 a day for everyone together |

### Turn it on

Create a key in [Google AI Studio](https://aistudio.google.com/api-keys) and set it as `GEMINI_API_KEY` before starting the dashboard. The tab appears only when a key is set. Never put the key in the code.

| Optional setting | Default |
| --- | --- |
| `ASK_DATA_MODEL` | `gemini-helium` |
| `ASK_DATA_THINKING` | `medium` |
| `ASK_DATA_DAILY_LIMIT` | `50` |

### Tests

```bash
pip install pytest
python -m pytest tests -q    # uses a stand-in for the model, needs no key
python evals/run_eval.py     # asks the real model 25 questions, needs a key
```

The 25 questions include spelling mistakes and questions the data cannot answer. The expected answers were worked out separately with pandas. Gemini (`gemini-helium`, medium thinking) passed 25 of 25, asked between 28 and 31 December 2026. It is a small test set, so this does not mean every answer will be right.

## Dataset

The analysis uses the UK Department for Transport's [Road Safety Open Data](https://www.gov.uk/government/statistical-data-sets/road-safety-open-data). The prepared dataset covers 1 January–30 June 2025 and contains 48,201 collision records, 59,268 casualties, and an average of 1.81 vehicles per collision.

The repository includes the original data, the refined dashboard dataset, and the cleaning notebook so the preparation work is inspectable.

## Technology

Python, Shiny for Python, pandas, NumPy, Plotly, the Gemini API, pytest, Matplotlib, Seaborn, ipyleaflet, shinywidgets, and Jupyter.

## Run locally

1. Clone the repository and enter it:

   ```bash
   git clone https://github.com/Carlson29/UK-Collision-Data-Dashboard.git
   cd UK-Collision-Data-Dashboard
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   ```

3. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Start the dashboard:

   ```bash
   shiny run --reload collision_dashboard.py
   ```

5. Open the local address shown in the terminal, normally `http://127.0.0.1:8000`.

`refined_collisions.csv` must remain alongside `collision_dashboard.py` because the application loads it with a relative path.

## Repository guide

| File | Purpose |
| --- | --- |
| `collision_dashboard.py` | Shiny application and interactive visualisations |
| `ask_data.py` | The three counting functions |
| `assistant.py` | Connects a question to the functions through Gemini |
| `ask_tab.py` | The "Ask the data" tab |
| `evals/` | 25 test questions and the script that scores them |
| `tests/` | Automated tests |
| `data_cleaning.ipynb` | Data preparation and quality checks |
| `refined_collisions.csv` | Prepared dashboard dataset |
| `collision.csv` | Source collision data used by the project |
| `guide.xlsx` | Dataset field/reference guide |
| `uk_collision_dashboard_report.pdf` | Supporting analysis report |

## Notes

This project is an analytical portfolio project. Its charts describe the supplied dataset and should not be treated as operational road-safety advice.

## Author

Built by [Carlson](https://github.com/Carlson29).
