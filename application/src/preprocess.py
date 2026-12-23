import glob
import os
import pandas as pd
from sklearn.model_selection import train_test_split

INPUT_DIR = "/opt/ml/processing/input"
TRAIN_OUTPUT_PATH = "/opt/ml/processing/train/train.csv"
VAL_OUTPUT_PATH = "/opt/ml/processing/validation/validation.csv"

def main():
    csv_files = glob.glob(os.path.join(INPUT_DIR, "*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {INPUT_DIR}")
    input_path = csv_files[0]
    print(f"Reading input file: {input_path}")

    # Load CSV (handles both headerless UCI abalone.csv and files with headers)
    df = pd.read_csv(input_path, header=None)
    if str(df.iloc[0, 0]).lower() in ["sex", "m", "f", "i"] and str(df.iloc[0, -1]).isalpha():
        df = pd.read_csv(input_path)

    df = df.dropna()

    # Encode categorical first column ('Sex': M/F/I -> 0/1/2) for XGBoost
    if df.iloc[:, 0].dtype == object:
        df.iloc[:, 0] = df.iloc[:, 0].map({"M": 0, "F": 1, "I": 2}).fillna(0).astype(int)

    # Move target (last column: 'Rings') to column 0 for SageMaker built-in XGBoost
    target_col = df.columns[-1]
    feature_cols = [c for c in df.columns if c != target_col]
    df = df[[target_col] + feature_cols]

    train_df, val_df = train_test_split(df, test_size=0.2, random_state=42)

    os.makedirs(os.path.dirname(TRAIN_OUTPUT_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(VAL_OUTPUT_PATH), exist_ok=True)

    train_df.to_csv(TRAIN_OUTPUT_PATH, index=False, header=False)
    val_df.to_csv(VAL_OUTPUT_PATH, index=False, header=False)
    print(f"Saved {len(train_df)} train rows and {len(val_df)} validation rows.")

if __name__ == "__main__":
    main()
