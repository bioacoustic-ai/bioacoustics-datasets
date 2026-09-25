import json
import random
from datetime import datetime
from pathlib import Path

from pydantic import AnyHttpUrl, BaseModel, PositiveFloat, PositiveInt


class Dataset(BaseModel):
    additionalDescription: str | None = None
    annotationsType: str | None = None
    captureDevice: str | None = None
    continent: str | None = None
    countryCode: str | list[str] | None = None
    creators: list[str] | None = None
    datePublished: datetime | str | None = None
    description: str | None = None
    labellingLevel: str | None = None
    license: str | None = None
    lifeStage: str | None = None
    locality: str | None = None
    minAndMaxRecordingDuration: str | None = None
    name: str
    numAnnotations: PositiveInt | None = None
    numAudioFiles: PositiveInt | None = None
    numClasses: PositiveInt | None = None
    numSpecies: PositiveInt | None = None
    paperLink: AnyHttpUrl | None = None
    physicalSetting: str | None = None
    provider: str | None = None
    recordingPeriod: str | None = None
    recordingType: str | None = None
    sampleRate: PositiveInt | None = None
    sizeInGb: PositiveFloat | None = None
    taxonomicClass: str | None = None
    title: str | None = None
    totalDuration: PositiveFloat | None = None
    url: AnyHttpUrl
    version: str | None = None


def read_json(file_path: Path) -> dict:
    with open(file_path) as f:
        data = json.load(f)
    return data


# just try some figures with a subset of all the data
def get_subset_datasets(num_datasets):
    datasets_folder = Path(__file__).parent.parent / "datasets_json"
    all_datasets = list(datasets_folder.rglob("*.json"))
    random.seed = 42
    subset_list = random.sample(all_datasets, k=num_datasets)
    return subset_list
