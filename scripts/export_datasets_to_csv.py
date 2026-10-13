from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    field_validator,
)

from scripts.utils import read_json


class DatasetPaper(BaseModel):
    name: str  # identifier of the dataset, each name should be unique
    url: AnyHttpUrl
    paperLink: AnyHttpUrl | None = None
    collectionType: str | None = None
    locality: str | None = None
    coordinates: list[str] | list[list[str]] | None = None
    datePublished: date | None | str = None
    isSubset: bool | None = None
    labellingLevel: str | None = None
    license: str | None = None
    numAnnotations: NonNegativeInt | None = None
    annotationsType: str | None = None
    numClasses: PositiveInt | list[PositiveInt] | str | None = None
    tasks: str | list[str] | None = None
    physicalSetting: str | None = None
    recordingType: str | None = None
    taxonomicClass: str | None = None
    totalAnnotatedDuration: NonNegativeFloat | None = None
    totalDuration: NonNegativeFloat | None = None

    @field_validator("*", mode="before")
    @classmethod
    def empty_to_zero(cls, v: Any) -> Any:
        if v == "":
            return None
        return v

    @field_validator("datePublished", mode="before")
    @classmethod
    def convert_datetime(cls, v):
        if v is None:
            return v

        if isinstance(v, datetime):
            return v.date()

        date_published = datetime.fromisoformat(v.split("T")[0]).date()
        return date_published


def export_datasets_to_csv(datasets_folder: Path, output_csv_path: Path) -> None:
    """
    Export the datasets in the datasets_folder to a CSV file at output_csv_path.
    """

    datasets = []
    for dataset_file in datasets_folder.glob("*.json"):
        dataset_dict = read_json(dataset_file)
        dataset = DatasetPaper(**dataset_dict)
        datasets.append(dataset.model_dump())

    df = pd.DataFrame(datasets)
    df.to_csv(output_csv_path, index=False)


if __name__ == "__main__":
    datasets_folder = Path(__file__).parent.parent / "datasets_paper_version"
    output_csv_path = Path(__file__).parent.parent / "datasets_summary.csv"
    export_datasets_to_csv(datasets_folder, output_csv_path)
