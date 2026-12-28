# UK Collision Data Dashboard

An interactive Shiny for Python dashboard for exploring UK road-safety data. It turns 48,201 collision records from the first half of 2025 into maps, headline indicators, filtered comparisons, and risk-focused visualisations.

## Live dashboard

**[Explore the deployed dashboard](https://019de9c2-b858-502c-496c-abe2e98ca1cd.share.connect.posit.cloud/)**

## What you can explore

- Headline collision, casualty, and vehicle indicators
- Geographic collision and cluster maps
- Severity, time-of-day, weekday, road type, weather, light, and surface-condition patterns
- Urban/rural, speed-limit, weekend, and high-risk comparisons
- Interactive filters for date, hour, severity, road type, weather, road condition, lighting, and area type

## Dataset

The analysis uses the UK Department for Transport's [Road Safety Open Data](https://www.gov.uk/government/statistical-data-sets/road-safety-open-data). The prepared dataset covers 1 January–30 June 2025 and contains 48,201 collision records, 59,268 casualties, and an average of 1.81 vehicles per collision.

The repository includes the original data, the refined dashboard dataset, and the cleaning notebook so the preparation work is inspectable.

## Technology

Python, Shiny for Python, pandas, NumPy, Plotly, Matplotlib, Seaborn, ipyleaflet, shinywidgets, and Jupyter.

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
   pip install shiny pandas numpy matplotlib seaborn shinywidgets ipyleaflet ipywidgets plotly libsass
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
| `data_cleaning.ipynb` | Data preparation and quality checks |
| `refined_collisions.csv` | Prepared dashboard dataset |
| `collision.csv` | Source collision data used by the project |
| `guide.xlsx` | Dataset field/reference guide |
| `uk_collision_dashboard_report.pdf` | Supporting analysis report |

## Notes

This project is an analytical portfolio project. Its charts describe the supplied dataset and should not be treated as operational road-safety advice.

## Author

Built by [Carlson](https://github.com/Carlson29).
