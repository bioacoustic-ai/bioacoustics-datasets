from pathlib import Path

import cartopy.crs as ccrs
import numpy as np
import pandas as pd
import seaborn as sns
import seaborn.objects as so
from adjustText import adjust_text
from matplotlib import pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, ListedColormap, LogNorm

from scripts_review_paper.get_geographical_coordinates import (
    get_missing_geographical_coordinates,
)
from scripts_review_paper.utils import DatasetPaper

# plots that we would like to do:
# - geographical coverage (but I would need some more specific localisation information)


# WARNING: will explode the datasets with multiple tasks, so the number of datasets will be higher than the actual number of datasets in the CSV file. This is not a problem for the plots, but it is something to keep in mind.
def rename_and_explode_tasks(df: pd.DataFrame) -> pd.DataFrame:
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

        df = rename_and_explode_tasks(df)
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
        df = rename_and_explode_tasks(df)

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
    
    def plot_tasks_vs_num_annot_pie_chart(self):
        df = self.datasets_df.copy()
        #### ATTENTION!!!! ####
        wytham_idx = df[df["name"] == "Wytham great tit song dataset"].index
        df.drop(wytham_idx, inplace=True)
        df = df[["tasks", "numAnnotations"]]
        df = rename_and_explode_tasks(df)


        # count the occurences of each task
        counts = df.groupby("tasks")["numAnnotations"].sum().reset_index()
        # plot the pie chart
        colors = sns.color_palette("pastel")

        fig, ax = plt.subplots(figsize=(9, 9))

        wedges, texts, autotexts = ax.pie(
            counts["numAnnotations"],
            labels=counts["tasks"].str.capitalize(),
            colors=colors,
            startangle=90,
            autopct="%.0f%%",
            wedgeprops=dict(width=0.6),
            textprops=dict(fontsize=self.plot_font_size),
        )

        plt.savefig(self.plot_folder / "tasks_num_annots.png", bbox_inches="tight")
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

    #TODO: test that I have the right number of datasets
    def get_geographical_coordinates(self):
        df = self.datasets_df.copy()

        # filter datasets and find datasets without geographical coordinates
        df = df[df["physicalSetting"] == "Natural"]
        df = df[df["isSubset"] == False]
        df_missing_coords = df[df["coordinates"].isna()]
        #df_missing_coords.to_csv(self.plot_folder / "datasets_missing_coordinates.csv", index=False)
        df_missing_coords_fixed = get_missing_geographical_coordinates(df_missing_coords)
        df = pd.concat([df[df["coordinates"].notna()], df_missing_coords_fixed])
        df = df[["coordinates", "numAnnotations", "collectionType" ]] #TODO: also look at the duration! I think it would paint a different picture

        # plot both recorded and constructed datasets on the same map, then one for each (or maybe, try to plot both with different colours? If one had both, then plot in a third colour)
        self.plot_annotations_map_by_collection_type(df)

    def plot_annotations_map_by_collection_type(
        self,
        df: pd.DataFrame,
        filename: str = "annotations_map_by_collection_type.png",
        gridsize: int = 80,
    ):
        """Hexbin map (Equal Earth projection) of the annotations of recorded and
        constructed datasets.

        The hue of a hexagon is the share of its annotations that come from
        constructed datasets (blue: recorded, grey: mixed, orange: constructed), and
        its lightness the (log) number of annotations (light: fewest, dark: most).
        The annotations of each dataset are split equally across its locations, and
        those of "Recorded, Constructed" datasets count half for each type.

        Args:
            df (pd.DataFrame): with columns `coordinates` ([lat, lon] or [[lat, lon], ...]),
                `numAnnotations` and `collectionType`.
            filename (str): name of the saved figure.
            gridsize (int): number of hexagons along the x-axis of the map.
        """
        constructed_share = {"Recorded": 0.0, "Constructed": 1.0, "Recorded, Constructed": 0.5}

        # one row per location, weighted by the annotations of its dataset
        lats, lons, recorded_weights, constructed_weights = [], [], [], []
        for _, row in df.iterrows():
            coords = row["coordinates"]
            if coords is None or pd.isna(row["numAnnotations"]):
                continue
            if row["collectionType"] not in constructed_share:
                print(f"Unknown collectionType {row['collectionType']!r}, dataset skipped")
                continue
            if not isinstance(coords[0], list):
                coords = [coords]
            weight = row["numAnnotations"] / len(coords)
            share = constructed_share[row["collectionType"]]
            for lat, lon in coords:
                lats.append(lat)
                lons.append(lon)
                recorded_weights.append(weight * (1 - share))
                constructed_weights.append(weight * share)
        n_skipped = len(df) - df["numAnnotations"].notna().sum()
        print(f"Plotting {len(df)} datasets with {len(lats)} locations on the map")
        if n_skipped:
            print(f"{n_skipped} dataset(s) without numAnnotations are not on the map")

        projection = ccrs.EqualEarth()
        points = projection.transform_points(
            ccrs.PlateCarree(), np.array(lons), np.array(lats)
        )
        x, y = points[:, 0], points[:, 1]
        extent = (*projection.x_limits, *projection.y_limits)

        fig, ax = plt.subplots(figsize=(16, 9), subplot_kw={"projection": projection})
        ax.set_global()

        # grey hexagons over the whole map
        empty = ax.hexbin(
            x,
            y,
            gridsize=gridsize,
            extent=extent,
            cmap=ListedColormap(["#f0efec"]),
            edgecolors="white",
            linewidths=0.3,
        )
        empty.set_clip_path(ax.patch)

        # sum the annotations of each type per hexagon (same grid as the grey
        # hexagons), then remove these helper collections
        sums = {}
        for name, weights in (("recorded", recorded_weights), ("constructed", constructed_weights)):
            helper = ax.hexbin(
                x, y, C=weights, reduce_C_function=np.sum, gridsize=gridsize, extent=extent
            )
            sums[name] = (helper.get_offsets().copy(), np.asarray(helper.get_array()))
            hexagon = helper.get_paths()[0].vertices.copy()  # centred on (0, 0)
            helper.remove()
        centres = sums["recorded"][0]
        assert np.array_equal(centres, sums["constructed"][0])
        recorded, constructed = sums["recorded"][1], sums["constructed"][1]
        total = recorded + constructed
        keep = total > 0
        centres, total = centres[keep], total[keep]
        share = constructed[keep] / total

        # blue (recorded) -> grey (mixed) -> orange (constructed)
        cmap = LinearSegmentedColormap.from_list(
            "recorded_constructed", ["#2a78d6", "#a8a6a0", "#eb6834"]
        )
        # annotations per hexagon on a log scale, from 0 (fewest) to 1 (most)
        annotations_norm = LogNorm(vmin=total.min(), vmax=total.max())

        def bivariate_colours(share, n_annotations):
            """Hue from the share of constructed annotations, lightness from
            the number of annotations: light tint (fewest) -> base colour ->
            dark shade (most)."""
            base = cmap(np.asarray(share, dtype=float))[..., :3]
            t = np.clip(annotations_norm(n_annotations), 0, 1)[..., None]
            light = 0.3 * base + 0.7  # mixed with white
            dark = 0.5 * base
            return np.where(
                t < 0.5,
                light + (base - light) * (t / 0.5),
                base + (dark - base) * ((t - 0.5) / 0.5),
            )

        hexagons = PolyCollection(
            [centre + hexagon for centre in centres],
            facecolors=bivariate_colours(share, total),
            edgecolors="white",
            linewidths=0.3,
        )
        hexagons.set_clip_path(ax.patch)
        ax.add_collection(hexagons)

        # 2D colour legend in the empty bottom-left corner, outside the globe
        n_steps = 5
        legend_share, legend_log_annotations = np.meshgrid(
            np.linspace(0, 1, n_steps),
            np.linspace(np.log10(total.min()), np.log10(total.max()), n_steps),
        )
        legend_ax = ax.inset_axes([0.0, 0.03, 0.13, 0.23])
        legend_ax.imshow(
            bivariate_colours(legend_share, 10.0**legend_log_annotations),
            origin="lower",
            aspect="auto",
            extent=(0, 1, legend_log_annotations.min(), legend_log_annotations.max()),
        )
        legend_ax.set_xticks([0.1, 0.9], labels=["Recorded", "Constructed"])
        exponents = np.arange(
            np.ceil(legend_log_annotations.min()), np.floor(legend_log_annotations.max()) + 1, 2
        )
        legend_ax.set_yticks(exponents, labels=[f"$10^{{{int(e)}}}$" for e in exponents])
        legend_ax.set_ylabel("Annotations", fontsize=self.plot_font_size * 0.6)
        legend_ax.tick_params(labelsize=self.plot_font_size * 0.55, length=0)
        for spine in legend_ax.spines.values():
            spine.set_visible(False)

        ax.coastlines(linewidth=0.5, color="#6b6b6b")
        ax.spines["geo"].set_edgecolor("#6b6b6b")

        fig.savefig(self.plot_folder / filename, bbox_inches="tight", dpi=self.save_dpi)
        plt.close(fig)
    
    def plot_categorical_info_per_taxa(self, min_datasets_per_taxon: int = 5):
        """Stacked bar plot of the number of datasets for each value of isSubset,
        physicalSetting and recordingType, split by taxonomic class.

        Args:
            min_datasets_per_taxon (int): taxonomic classes present in fewer
                datasets are grouped as "other".
        """
        df = self.datasets_df.copy()
        df = df[["taxonomicClass", "physicalSetting", "recordingType", "isSubset"]]

        # group the rare taxonomic classes as "other"
        taxa_counts = df["taxonomicClass"].value_counts()
        df["taxonomicClass"] = df["taxonomicClass"].where(
            df["taxonomicClass"].map(taxa_counts) >= min_datasets_per_taxon, "other"
        )
        # most common taxa at the bottom of the stacks, "other" at the top
        taxa = [t for t in taxa_counts.index if t in set(df["taxonomicClass"])]
        if "other" in set(df["taxonomicClass"]):
            taxa.append("other")

        # (column, group label, {value: bar label}), in plotting order
        categories = [
            ("isSubset", "Subset", {True: "Yes", False: "No"}),
            (
                "physicalSetting",
                "Physical setting",
                {"Natural": "Natural", "Artificial": "Artificial", "Both": "Both"},
            ),
            (
                "recordingType",
                "Recording type",
                {"Focal": "Focal", "Soundscape": "Soundscape", "Both": "Both"},
            ),
        ]

        # one row per bar, one column per taxon
        bars = []
        for column, group_label, value_labels in categories:
            unknown = set(df[column].dropna()) - set(value_labels)
            if unknown:
                print(f"{column}: values {unknown} are not plotted")
            for value, bar_label in value_labels.items():
                counts = df.loc[df[column] == value, "taxonomicClass"].value_counts()
                if counts.sum() > 0:
                    bars.append((group_label, bar_label, counts.reindex(taxa, fill_value=0)))

        # x positions, with a gap between the categories
        positions, group_centres, x = [], {}, 0.0
        for i, (group_label, _, _) in enumerate(bars):
            if i > 0 and group_label != bars[i - 1][0]:
                x += 0.8
            positions.append(x)
            group_centres.setdefault(group_label, []).append(x)
            x += 1.0

        colors = dict(zip(taxa, sns.color_palette("pastel")))
        colors["other"] = "#c8c6c1"

        fig, ax = plt.subplots(figsize=(16, 9))
        bottoms = np.zeros(len(bars))
        for taxon in taxa:
            heights = np.array([counts[taxon] for _, _, counts in bars])
            ax.bar(
                positions,
                heights,
                bottom=bottoms,
                width=0.9,
                color=colors[taxon],
                edgecolor="white",
                linewidth=1.5,
                label=taxon.capitalize(),
            )
            bottoms += heights

        # total number of datasets above each bar
        for position, total in zip(positions, bottoms):
            ax.text(
                position,
                total + 1,
                f"{int(total)}",
                ha="center",
                va="bottom",
                fontsize=self.plot_font_size * 0.7,
            )

        ax.set_xticks(
            positions,
            labels=[bar_label for _, bar_label, _ in bars],
            rotation=45,
            ha="right",
            rotation_mode="anchor",
        )
        ax.tick_params(labelsize=self.plot_font_size * 0.8)
        ax.tick_params(axis="x", length=0)
        # category names below the bar labels
        for group_label, xs in group_centres.items():
            ax.text(
                np.mean(xs),
                -0.25,
                group_label,
                transform=ax.get_xaxis_transform(),
                ha="center",
                va="top",
                fontsize=self.plot_font_size,
            )
        ax.set_ylabel("Number of datasets", fontsize=self.plot_font_size)
        ax.set_ylim(0, bottoms.max() * 1.1)
        ax.spines[["top", "right"]].set_visible(False)

        # legend in the same order as the stacks (top to bottom)
        handles, labels = ax.get_legend_handles_labels()
        ax.legend(
            handles[::-1],
            labels[::-1],
            title="Taxonomic class",
            loc="upper left",
            bbox_to_anchor=(1.0, 1.0),
            frameon=False,
            fontsize=self.plot_font_size * 0.8,
            title_fontsize=self.plot_font_size * 0.8,
        )

        fig.savefig(
            self.plot_folder / "categorical_info_per_taxa.png",
            bbox_inches="tight",
            dpi=self.save_dpi,
        )
        plt.close(fig)

        


def plot_plots(datasets_csv_path) -> None:
    plotter = DatasetsPlotter(datasets_csv_path=datasets_csv_path)
    #print(plotter.datasets_df.dtypes)
    plotter.plot_tasks_vs_num_annot_pie_chart()
    #plotter.plot_taxa_over_time()
    #plotter.plot_num_cat_duration()
    #plotter.plot_tasks_over_time()
    #plotter.plot_tasks_pie_chart()
    #plotter.plot_num_classes_vs_num_annotations()
    #plotter.get_geographical_coordinates()
    plotter.plot_categorical_info_per_taxa()

if __name__ == "__main__":
    plot_plots(
        datasets_csv_path=Path.home()
        / "Downloads"
        / "Bioacoustics datasets - All the datasets.csv"
    )
