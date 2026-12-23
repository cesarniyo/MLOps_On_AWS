import os
import tarfile
import pandas as pd
import xgboost as xgb

TRAIN_PATH = "/opt/ml/processing/train/train.csv"
VAL_PATH = "/opt/ml/processing/validation/validation.csv"
MODEL_OUTPUT_DIR = "/opt/ml/processing/model"


def main():
    train_df = pd.read_csv(TRAIN_PATH, header=None)
    val_df = pd.read_csv(VAL_PATH, header=None)

    dtrain = xgb.DMatrix(train_df.iloc[:, 1:], label=train_df.iloc[:, 0])
    dval = xgb.DMatrix(val_df.iloc[:, 1:], label=val_df.iloc[:, 0])

    params = {
        "objective": "reg:squarederror",
        # "objective": "binary:logistic",
        "max_depth": 5,
        "eta": 0.2,
    }
    bst = xgb.train(
        params=params,
        dtrain=dtrain,
        num_boost_round=100,
        evals=[(dval, "validation")],
    )

    os.makedirs(MODEL_OUTPUT_DIR, exist_ok=True)
    model_file = os.path.join(MODEL_OUTPUT_DIR, "xgboost-model")
    bst.save_model(model_file)

    tar_path = os.path.join(MODEL_OUTPUT_DIR, "model.tar.gz")
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(model_file, arcname="xgboost-model")
    os.remove(model_file)
    print(f"Saved model archive to {tar_path}")


if __name__ == "__main__":
    main()
