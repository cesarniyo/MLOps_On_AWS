import glob
import os
import tarfile
import pandas as pd
import xgboost as xgb

MODEL_INPUT_DIR = "/opt/ml/processing/model"
DATA_INPUT_DIR = "/opt/ml/processing/input"
OUTPUT_DIR = "/opt/ml/processing/output"

def main():
    tar_path = os.path.join(MODEL_INPUT_DIR, "model.tar.gz")
    with tarfile.open(tar_path, "r:gz") as tar:
        tar.extractall(path=MODEL_INPUT_DIR)

    bst = xgb.Booster()
    bst.load_model(os.path.join(MODEL_INPUT_DIR, "xgboost-model"))

    csv_files = glob.glob(os.path.join(DATA_INPUT_DIR, "*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {DATA_INPUT_DIR}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for csv_path in csv_files:
        print(f"Scoring {csv_path}...")
        df = pd.read_csv(csv_path, header=None)

        # If raw 9-column Abalone CSV is passed, encode Sex and drop the 9th target column
        if df.shape[1] == 9:
            if df.iloc[:, 0].dtype == object:
                df.iloc[:, 0] = df.iloc[:, 0].map({"M": 0, "F": 1, "I": 2}).fillna(0).astype(int)
            df = df.iloc[:, :8]
        elif df.shape[1] == 8 and df.iloc[:, 0].dtype == object:
            df.iloc[:, 0] = df.iloc[:, 0].map({"M": 0, "F": 1, "I": 2}).fillna(0).astype(int)

        dmatrix = xgb.DMatrix(df)
        preds = bst.predict(dmatrix)

        out_name = os.path.basename(csv_path) + ".out"
        out_path = os.path.join(OUTPUT_DIR, out_name)
        pd.Series(preds).to_csv(out_path, index=False, header=False)
        print(f"Wrote {len(preds)} predictions to {out_path}")

if __name__ == "__main__":
    main()
