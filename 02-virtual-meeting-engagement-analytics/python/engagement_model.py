"""
Virtual Meeting Engagement - Classification Model
-------------------------------------------------
Predicts whether a user is a high-engagement meeting participant
(camera turn-on rate at or above the population average) from their
region, job family, business unit and meeting activity.

Usage:
    pip install -r requirements.txt
    python engagement_model.py
"""

from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "meeting_engagement_anonymised.csv"


def load_data(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path).rename(columns={
        "Call Count": "Call_Count",
        "Meetings Attended Count": "Meetings_Attended",
        "Audio Duration In Seconds": "Audio_Duration",
        "Video Duration In Seconds": "Video_Duration",
        "JobFamily": "Job_Family",
        "Business": "Business_Unit",
    })
    # KPI: share of total call time with camera on
    total = df["Video_Duration"] + df["Audio_Duration"]
    df = df[total > 0].copy()
    df["Camera_Turn_On_Rate"] = df["Video_Duration"] / total[total > 0]
    # Target: at or above the average camera turn-on rate
    df["High_Engagement"] = (df["Camera_Turn_On_Rate"] >= df["Camera_Turn_On_Rate"].mean()).astype(int)
    return df


def build_model() -> Pipeline:
    categorical = ["Region", "Job_Family", "Business_Unit"]
    numeric = ["Meetings_Attended", "Call_Count"]
    preprocess = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), categorical),
        ("num", StandardScaler(), numeric),
    ])
    return Pipeline([
        ("preprocess", preprocess),
        ("classifier", LogisticRegression(max_iter=1000)),
    ])


def main() -> None:
    df = load_data(DATA_PATH)
    X = df[["Region", "Job_Family", "Business_Unit", "Meetings_Attended", "Call_Count"]]
    y = df["High_Engagement"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.3, random_state=42, stratify=y
    )

    model = build_model()
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    print(f"Rows: {len(df):,}  |  High-engagement share: {y.mean():.1%}")
    print(f"Model accuracy: {accuracy_score(y_test, y_pred):.2f}")
    print("\nConfusion matrix:")
    print(confusion_matrix(y_test, y_pred))
    print("\nClassification report:")
    print(classification_report(y_test, y_pred))


if __name__ == "__main__":
    main()
