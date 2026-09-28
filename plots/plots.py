from pathlib import Path

import pandas as pd
import seaborn.objects as so

from plots.utils import Dataset, get_subset_datasets, read_json


# plots that we would like to do:
# - geographical coverage (but I would need some more specific localisation information)
# - evolution of taxa over time (on a stacked bar plot)
#
class DatasetsPlotter:
    def __init__(self, num_datasets: int) -> None:
        datasets_paths = get_subset_datasets(num_datasets)
        self.datasets_paths = datasets_paths
        datasets_dict = [read_json(data_path) for data_path in datasets_paths]

        # validate the fields and format them the way we want
        self.datasets = [
            Dataset(**dataset_dict) for dataset_dict in datasets_dict
        ]  # doesn't work but maybe I don't need it
        self.datasets_df = pd.DataFrame([dict(val_dat) for val_dat in self.datasets])

    def plot_taxa_over_time(self):
        df = self.datasets_df.copy()
        df["datePublished"] = pd.to_datetime(df["datePublished"], format="%Y%m%d")

        print(df[["datePublished", "taxonomicClass"]].head())

        # Number of datasets published on each date, per taxon
        df = (
            df.groupby(["datePublished", "taxonomicClass"])
            .size()
            .reset_index(name="count")
            .sort_values("datePublished")
        )

        dates = pd.date_range(
            df["datePublished"].min(),
            df["datePublished"].max(),
            freq="D",
        )

        taxa = df["taxonomicClass"].unique()

        df = (
            df.set_index(["datePublished", "taxonomicClass"])
            .reindex(
                pd.MultiIndex.from_product(
                    [dates, taxa],
                    names=["datePublished", "taxonomicClass"],
                ),
                fill_value=0,
            )
            .reset_index()
        )

        df["numDatasets"] = df.groupby("taxonomicClass")["count"].cumsum()
        print(df.head())

        p = (
            so.Plot(
                df,
                x="datePublished",
                y="numDatasets",
                color="taxonomicClass",
            )
            .add(
                so.Area(alpha=0.7),
                so.Stack(),
            )
            .plot()
        )

        p.show()

        p.save(Path(__file__).parent / "taxa_over_time.png", bbox_inches="tight")


def plot_plots(num_datasets: int) -> Path:
    plotter = DatasetsPlotter(num_datasets=num_datasets)
    # print(plotter.datasets_df.dtypes)
    plotter.plot_taxa_over_time()


if __name__ == "__main__":
    plot_plots(num_datasets=20)
