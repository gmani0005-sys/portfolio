# Virtual Meeting Engagement Analytics

**Power BI · DAX · Python (scikit-learn) · KPI Design**

How engaged are employees in virtual meetings, and what predicts it? This project analyses meeting activity for **~30,000 users** across regions, countries, business units and job families. It combines a Power BI dashboard with a Python classification model.

![Engagement Overview](screenshots/01_engagement_overview.png)

---

## KPIs

| KPI | Definition |
|---|---|
| **Camera Turn-On Rate** | Video duration ÷ (video + audio duration) |
| **Call Meeting Engagement Ratio** | Call count ÷ meetings attended |
| **Meeting Volume Bucket** | Users grouped by meetings attended: 0–50, 51–100, 101–200, 200+ |
| **Engagement Band** | High if the user's camera rate is at or above the population average, otherwise Low |

## Key insights

- The average **camera turn-on rate is 35.5%**, so most meeting time is audio-only.
- **Regional gap:** Europe 38.1%, Americas 33.0%, APAC & MEA 28.2%.
- **Meeting load is concentrated:** about 69% of users attend 50 meetings or fewer, and only 30 users attend more than 200.
- **54% of users** fall into the high-engagement band.
- A logistic regression on region, job family, business unit and meeting activity predicts the high-engagement band with **70% accuracy** (F1 0.74 for the high-engagement class). Profile and activity carry real signal, but individual behaviour explains much of the rest.

---

## What I built

**Power BI dashboard**
- KPI cards: camera turn-on rate, engagement ratio and meeting volume
- Slicers for country, division and job family
- Camera rate and engagement ratio for the top 10 countries
- Treemap of camera rate by region
- Camera rate by business unit
- Users by meeting-volume bucket and region (stacked column)
- Users by engagement band (donut)

**Python model** ([`python/engagement_model.py`](python/engagement_model.py))
- Feature engineering: camera turn-on rate and a binary engagement target
- Scikit-learn pipeline: one-hot encoding plus scaling, then logistic regression
- Stratified 70/30 train-test split, with a confusion matrix and classification report

```
Rows: 29,999  |  High-engagement share: 53.9%
Model accuracy: 0.70
```

---

## Repository contents

| Folder | Contents |
|---|---|
| [`report/`](report/) | Power BI report (`.pbix`) |
| [`data/`](data/) | Anonymised dataset (`meeting_engagement_anonymised.csv`) |
| [`python/`](python/) | Classification model and `requirements.txt` |
| [`screenshots/`](screenshots/) | Dashboard images |

## Run the model

```bash
cd python
pip install -r requirements.txt
python engagement_model.py
```

> **Data note:** the `data/` folder and the Python model use an anonymised copy of the dataset, with sequential user IDs and generic business-unit and division labels.
