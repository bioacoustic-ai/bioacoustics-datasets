from plots.utils import Dataset, get_subset_datasets, read_json


# plots that we would like to do:
# - geographical coverage (but I would need some more specific localisation information)
# - evolution of taxa over time (on a stacked bar plot)
#
class Plotter:
    def __init__(self, num_datasets: int) -> None:
        datasets_paths = get_subset_datasets(num_datasets)
        self.datasets = [
            Dataset(**read_json(data_path)) for data_path in datasets_paths
        ]
