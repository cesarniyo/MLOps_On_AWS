import os
import pandas as pd
from sklearn.model_selection import train_test_split

INPUT_PATH = "/opt/ml/processing/input/train.csv"
TRAIN_OUTPUT_PATH = "/opt/ml/processing/train/train.csv"
VAL_OUTPUT_PATH = "/opt/ml/processing/validation/validation.csv"


def main():
    df = pd.read_csv(INPUT_PATH).dropna()

    # Move target (last column) to column 0 for SageMaker built-in XGBoost
    target_col = df.columns[-1]
    feature_cols = [c for c in df.columns if c != target_col]
    df = df[[target_col] + feature_cols]

    train_df, val_df = train_test_split(df, test_size=0.2, random_state=42)

    os.makedirs(os.path.dirname(TRAIN_OUTPUT_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(VAL_OUTPUT_PATH), exist_ok=True)

    # Built-in XGBoost requires headerless, index-free CSV files
    train_df.to_csv(TRAIN_OUTPUT_PATH, index=False, header=False)
    val_df.to_csv(VAL_OUTPUT_PATH, index=False, header=False)
    print(f"Saved {len(train_df)} train rows and {len(val_df)} validation rows.")


if __name__ == "__main__":
    main()
