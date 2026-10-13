import json
import random
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    field_validator,
)


class Dataset(BaseModel):
    additionalDescription: str | None = None
    captureDevice: str | None = None
    continent: str | None = None
    countryCode: str | list[str] | None = None
    creators: list[str] | None = None
    datePublished: date | None = None
    description: str | None = None
    labellingLevel: str | None = None
    license: str | None = None
    lifeStage: str | None = None
    locality: str | None = None
    minAndMaxRecordingDuration: str | None = None
    name: str
    numAnnotations: NonNegativeInt | None = None
    numAudioFiles: PositiveInt | None = None
    numClasses: PositiveInt | list[PositiveInt]
    numSpecies: PositiveInt | None = None
    paperLink: AnyHttpUrl | None = None
    physicalSetting: str | None = None
    provider: str | None = None
    recordingPeriod: str | None = None
    recordingType: str | None = None
    sampleRate: PositiveFloat | str | None = None
    sizeInGb: PositiveFloat | None = None
    taxonomicClass: str | None = None
    tasks: str | list[str]
    title: str | None = None
    totalAnnotatedDuration: PositiveFloat | None = None
    totalDuration: PositiveFloat | None = None

    # The mode before validates the raw values before pydantic parses them
    # I turn the empty strings to None
    @field_validator("*", mode="before")
    @classmethod
    def empty_to_zero(cls, v: Any) -> Any:
        if v == "":
            return None
        return v

    # to get a uniform date
    @field_validator("datePublished", mode="before")
    @classmethod
    def convert_datetime(cls, v):
        if v is None:
            return v

        if isinstance(v, datetime):
            return v.date()

        date_published = datetime.fromisoformat(v.split("T")[0]).date()
        return date_published

    @field_validator("taxonomicClass", mode="before")
    @classmethod
    def get_tax_class(cls, v: str):
        return v.split()[0]


def read_json(file_path: Path) -> dict:
    with open(file_path) as f:
        data = json.load(f)
    return data


# just try some figures with a subset of all the data
def get_subset_datasets(num_datasets):
    datasets_folder = Path(__file__).parent.parent / "datasets_json"
    all_datasets = list(datasets_folder.rglob("*.json"))
    all_datasets = sorted(all_datasets)
    random.seed(42)
    subset_list = random.sample(all_datasets, k=num_datasets)
    datasets_to_exclude = [
        "Congo Soundscapes.json",
        "BirdVox-ANAFCC.json",
        "WMW Bird DCASE.json",
        "ReefSet.json",
        "Zebra finch.json",
    ]
    tmp_subset_list = []
    for d in subset_list:
        if d.name in datasets_to_exclude:
            continue

        tmp_folder = Path(__file__).parent.parent / "datasets_json_subset"
        tmp_path = tmp_folder / d.name
        if not tmp_path.exists():
            shutil.copy(d, tmp_path)
        tmp_subset_list.append(tmp_path)
    return tmp_subset_list
