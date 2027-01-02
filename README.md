# Run Unwrapped locally

Install uv. [uv documentation](https://docs.astral.sh/uv/)

If `data/dataset_full.csv` is missing, put your tab-separated listening history there. From the project directory, install the dependencies and start the app.

```sh
uv sync
uv run main.py
```

Open [http://127.0.0.1:8050](http://127.0.0.1:8050).

To use a different tab-separated file with the same columns, set `SPOTIDASH_DATASET`.

```sh
SPOTIDASH_DATASET=path/to/listening-history.csv uv run main.py
```
