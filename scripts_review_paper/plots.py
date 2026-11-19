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


# WARNING: will explode the datasets with multiple tasks, so the number of datasets will be higher than the actual number of datasets in the CSV file. This is not a problem for the plots, but it is something to keep in mind.
def clean_up_tasks_column(df: pd.DataFrame) -> pd.DataFrame:
    context_tasks = [
        "EmitterID",
        "AddresseeID",
        "EmitterPreAction",
        "AddresseePreAction",
        "EmitterPostAction",
        "AddresseePostAction",
        "Environment characteristics",
    ]
    # rename context-like tasks to "Context", keeping each task once per dataset
    df["tasks"] = df["tasks"].apply(
        lambda tasks: list(
            dict.fromkeys(
                "context" if task in context_tasks else task.lower().strip()
                for task in (
                    tasks if isinstance(tasks, list) else [tasks.lower().strip()]
                )
            )
        )
    )
    df = df.explode(["tasks"], ignore_index=True)
    # group tasks present in 5 datasets or less as "other"
    task_counts = df["tasks"].map(df["tasks"].value_counts())
    df["tasks"] = df["tasks"].where(task_counts > 5, "other")
    return df

#TODO: check that the number of datasets is the same as in the csv file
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
        self.plot_font_size = 25
        self.save_dpi = 400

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

        fig, ax = plt.subplots(figsize=(10, 9))

        (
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
            .on(ax)
            .plot()
        )

        # .theme() is ignored when drawing on an existing Axes, so set sizes directly
        ax.tick_params(labelsize=self.plot_font_size)
        ax.xaxis.label.set_fontsize(self.plot_font_size)
        ax.yaxis.label.set_fontsize(self.plot_font_size)

        # Move the legend from the figure into the axes
        fig_legend = fig.legends[0]
        handles = fig_legend.legend_handles
        labels = [t.get_text().capitalize() for t in fig_legend.texts]
        fig.legends.remove(fig_legend)

        ax.legend(
            handles,
            labels,
            loc="upper left",
            frameon=False,
            fontsize=self.plot_font_size,
        )
        ax.set_xlabel("Date published")
        ax.set_ylabel("Number of datasets")

        fig.savefig(self.plot_folder / "taxa_over_time.png", bbox_inches="tight")
        plt.show()
        plt.close(fig)

    def plot_num_cat_duration(self):
        df: pd.DataFrame = self.datasets_df[
            [
                "name",
                "numClasses",
                "totalDuration",
                "labellingLevel",
                "totalAuditedDuration",
            ]
        ].copy()
        # datasets with multiple tasks: sum the number of classes over all tasks
        df["numClasses"] = df["numClasses"].apply(
            lambda x: sum(x) if isinstance(x, list) else x
        )
        print(df)

        # seaborn scatterplot to visualise the data
        fig, ax = plt.subplots(1, 1, figsize=(10, 6))
        sns.scatterplot(
            data=df,
            x=df["numClasses"],
            y=df["totalAuditedDuration"],
            hue=df["labellingLevel"],
            ax=ax,
            s=100
        )
        ax.set_yscale("log")
        ax.set_xscale("log")
        # Show tick values as plain numbers (10, 100, 0.1) instead of 10^1, 10^2, 10^-1
        ax.xaxis.set_major_formatter(lambda value, _: f"{value:g}")
        ax.yaxis.set_major_formatter(lambda value, _: f"{value:g}")

        # Font sizes for ticks, axis labels and legend (dataset names keep the default)
        ax.tick_params(which="both", labelsize=self.plot_font_size)
        ax.set_xlabel("Number of classes", fontsize=self.plot_font_size)
        ax.set_ylabel("Audited duration (hours)", fontsize=self.plot_font_size)
        legend = ax.get_legend()
        plt.setp(legend.get_texts(), fontsize=self.plot_font_size - 4)
        legend.set_title("Labelling level")
        legend.get_title().set_fontsize(self.plot_font_size - 4)

        # Label datasets with a high duration or many classes
        # (rows without a duration are not plotted, and NaN positions break adjust_text)
        subset_tot_ann_duration = df[
            (df["totalAuditedDuration"] > 1000) | (df["numClasses"] > 200)
        ].dropna(subset=["numClasses", "totalAuditedDuration"])
        texts_0 = []
        for _, row in subset_tot_ann_duration.iterrows():
            texts_0.append(
                ax.text(
                    row["numClasses"],
                    row["totalAuditedDuration"],
                    row["name"],
                )
            )

        adjust_text(
            texts_0,
            ax=ax,
            arrowprops=dict(arrowstyle="->", color="gray"),
        )
        plt.savefig(self.plot_folder / "num_cat_vs_duration.png", bbox_inches="tight")
        plt.close()

    def plot_tasks_over_time(self):
        df = self.datasets_df.copy()
        df = df[["datePublished", "tasks"]]
        df["datePublished"] = pd.to_datetime(df["datePublished"], format="%Y%m%d")

        df = clean_up_tasks_column(df)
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
        df = clean_up_tasks_column(df)

        # count the occurences of each task
        counts = df["tasks"].value_counts().reset_index()
        counts.columns = ["tasks", "count"]

        # plot the pie chart
        colors = sns.color_palette("pastel")

        fig, ax = plt.subplots(figsize=(9, 9))

        wedges, texts, autotexts = ax.pie(
            counts["count"],
            labels=counts["tasks"].str.capitalize(),
            colors=colors,
            startangle=90,
            autopct="%.0f%%",
            wedgeprops=dict(width=0.6),
            textprops=dict(fontsize=self.plot_font_size),
        )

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
        ax.set_xscale("log")

        # Label datasets with a high duration
        subset_tot_ann_duration = df[
            (df["numClasses"] > 200) & (df["numAnnotations"] > 10000)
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



def plot_plots(datasets_csv_path) -> None:
    plotter = DatasetsPlotter(datasets_csv_path=datasets_csv_path)
    print(plotter.datasets_df.dtypes)
    plotter.plot_taxa_over_time()
    plotter.plot_num_cat_duration()
    # plotter.plot_tasks_over_time()
    plotter.plot_tasks_pie_chart()
    #plotter.plot_num_classes_vs_num_annotations()

if __name__ == "__main__":
    plot_plots(
        datasets_csv_path=Path.home()
        / "Downloads"
        / "Bioacoustics datasets - All the datasets.csv"
    )
