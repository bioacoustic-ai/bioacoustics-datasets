from pathlib import Path

import numpy as np
import pandas as pd
import seaborn as sns
import seaborn.objects as so
from adjustText import adjust_text
from matplotlib import pyplot as plt

from scripts_review_paper.utils import DatasetPaper

# plots that we would like to do:
# - geographical coverage (but I would need some more specific localisation information)


class DatasetsPlotter:
    def __init__(self, datasets_csv_path) -> None:
        self.datasets_df = pd.read_csv(datasets_csv_path)
        self.datasets_df.drop("Responsible", axis=1, inplace=True)
        self.datasets_df = self.datasets_df[self.datasets_df["To exclude?"] == False]
        self.datasets_df = self.datasets_df[self.datasets_df["Done?"] == True]
        self.datasets_df.drop(["To exclude?", "Done?"], axis=1, inplace=True)
        self.datasets_df = self.datasets_df.replace({np.nan: None})

        datasets_list = self.datasets_df.to_dict("records")

        # validate the fields and format them the way we want
        self.datasets = [DatasetPaper(**dataset_dict) for dataset_dict in datasets_list]
        self.datasets_df = pd.DataFrame([dict(val_dat) for val_dat in self.datasets])
        self.plot_folder = Path(__file__).parent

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
        p.save(self.plot_folder / "taxa_over_time.png", bbox_inches="tight")
        plt.close()  # don't know if it's necessary

    def plot_num_cat_duration(self):
        df: pd.DataFrame = self.datasets_df[
            [
                "name",
                "numClasses",
                "totalDuration",
                "labellingLevel",
                "totalAuditedDuration",
                "tasks",
            ]
        ]
        # transform the dataset so that datasets with multiple tasks are split
        df = df.explode(["numClasses", "tasks"], ignore_index=True)
        print(df)

        # seaborn scatterplot to visualise the data
        fig, axs = plt.subplots(1, 2, figsize=(10, 6))
        sns.scatterplot(
            data=df,
            x=df["numClasses"],
            y=df["totalAuditedDuration"],
            hue=df["labellingLevel"],
            ax=axs[0],
        )
        axs[0].set_yscale("log")

        axs[1] = sns.scatterplot(
            data=df,
            x=df["numClasses"],
            y=df["totalDuration"],
            hue=df["labellingLevel"],
            ax=axs[1],
        )
        axs[1].set_yscale("log")

        # Label datasets with a high duration
        subset_tot_duration = df[(df["totalDuration"] > 90) | (df["numClasses"] > 100)]
        subset_tot_ann_duration = df[
            (df["totalAuditedDuration"] > 90) | (df["numClasses"] > 100)
        ]
        texts_0 = []
        texts_1 = []
        for _, row in subset_tot_ann_duration.iterrows():
            texts_0.append(
                axs[0].text(
                    row["numClasses"],
                    row["totalAuditedDuration"],
                    row["name"],
                )
            )
        for _, row in subset_tot_duration.iterrows():
            texts_1.append(
                axs[1].text(
                    row["numClasses"],
                    row["totalDuration"],
                    row["name"],
                )
            )
        adjust_text(
            texts_0,
            ax=axs[0],
            arrowprops=dict(arrowstyle="->", color="gray"),
        )
        adjust_text(
            texts_1,
            ax=axs[1],
            arrowprops=dict(arrowstyle="->", color="gray"),
        )
        axs[0].legend_.remove()
        plt.savefig(self.plot_folder / "num_cat_vs_duration.png", bbox_inches="tight")
        plt.close()

    def plot_tasks_over_time(self):
        df = self.datasets_df.copy()
        df = df[["datePublished", "tasks"]]
        df["datePublished"] = pd.to_datetime(df["datePublished"], format="%Y%m%d")
        df = df.explode(["tasks"], ignore_index=True)

        # Number of datasets published on each date, per taxon
        df = (
            df.groupby(["datePublished", "tasks"])
            .size()
            .reset_index(name="count")
            .sort_values("datePublished")
        )

        dates = pd.date_range(
            df["datePublished"].min(),
            df["datePublished"].max(),
            freq="D",
        )

        tasks = df["tasks"].unique()

        df = (
            df.set_index(["datePublished", "tasks"])
            .reindex(
                pd.MultiIndex.from_product(
                    [dates, tasks],
                    names=["datePublished", "tasks"],
                ),
                fill_value=0,
            )
            .reset_index()
        )

        df["numDatasets"] = df.groupby("tasks")["count"].cumsum()
        print(df.head())

        p = (
            so.Plot(
                df,
                x="datePublished",
                y="numDatasets",
                color="tasks",
            )
            .add(
                so.Area(alpha=0.7),
                so.Stack(),
            )
            .plot()
        )

        p.show()
        p.save(self.plot_folder / "tasks_over_time.png", bbox_inches="tight")
        plt.close()  # don't know if it's necessary

    def plot_tasks_pie_chart(self):
        df = self.datasets_df.copy()
        df = df[["tasks"]]
        df = df.explode(["tasks"], ignore_index=True)

        # count the occurences of each task
        counts = df["tasks"].value_counts().reset_index()
        counts.columns = ["tasks", "count"]

        # plot the pie chart
        colors = sns.color_palette("pastel")

        fig, ax = plt.subplots()

        wedges, texts, autotexts = ax.pie(
            counts["count"],
            labels=counts["tasks"],
            colors=colors,
            startangle=90,
            autopct="%.0f%%",
            wedgeprops=dict(width=0.5),
        )

        # ax.legend(wedges, labels, title="Classes", loc="center left", bbox_to_anchor=(1, 0, 0.5, 1))
        plt.savefig(self.plot_folder / "tasks.png", bbox_inches="tight")
        plt.show()
        plt.close()

    def plot_num_classes_vs_num_annotations(self):
        df: pd.DataFrame = self.datasets_df[
            [
                "name",
                "numAnnotations",
                "labellingLevel",
                "numClasses",
            ]
        ]

        df["numClasses"] = df["numClasses"].apply(
            lambda x: sum(x) if isinstance(x, list) else x
        )
        print(df)
        # seaborn scatterplot to visualise the data
        fig, ax = plt.subplots(figsize=(10, 6))
        sns.scatterplot(
            data=df,
            x=df["numClasses"],
            y=df["numAnnotations"],
            hue=df["labellingLevel"],
            ax=ax,
        )
        ax.set_yscale("log")

        # Label datasets with a high duration
        subset_tot_ann_duration = df[
            (df["numClasses"] > 50) & (df["numAnnotations"] > 10000)
        ]
        texts = []
        for _, row in subset_tot_ann_duration.iterrows():
            texts.append(
                ax.text(
                    row["numClasses"],
                    row["numAnnotations"],
                    row["name"],
                )
            )

        adjust_text(
            texts,
            ax=ax,
            arrowprops=dict(arrowstyle="->", color="gray"),
        )

        plt.savefig(
            self.plot_folder / "num_classes_vs_annotations.png", bbox_inches="tight"
        )
        plt.close()

    def plot_duration_over_time(self):
        df = self.datasets_df.copy()
        df["datePublished"] = pd.to_datetime(df["datePublished"], format="%Y%m%d")
        df = df[["datePublished", "totalDuration"]]
        sns.scatterplot(data=df, x=df["datePublished"], y=df["totalDuration"])

        plt.savefig(self.plot_folder / "duration_over_time.png", bbox_inches="tight")
        plt.show()
        plt.close()  # don't know if it's necessary


def plot_plots(datasets_csv_path) -> None:
    plotter = DatasetsPlotter(datasets_csv_path=datasets_csv_path)
    print(plotter.datasets_df.dtypes)
    # plotter.plot_taxa_over_time()
    plotter.plot_num_cat_duration()
    plotter.plot_tasks_over_time()
    plotter.plot_tasks_pie_chart()
    plotter.plot_num_classes_vs_num_annotations()
    plotter.plot_duration_over_time()


if __name__ == "__main__":
    plot_plots(
        datasets_csv_path=Path.home()
        / "Downloads"
        / "Bioacoustics datasets - All the datasets.csv"
    )
