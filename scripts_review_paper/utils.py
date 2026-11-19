import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveInt,
    field_validator,
    model_validator,
)


class DatasetPaper(BaseModel):
    name: str  # identifier of the dataset, each name should be unique
    url: AnyHttpUrl
    paperLink: AnyHttpUrl | None = None
    collectionType: str | None = None
    locality: str | None = None
    coordinates: list[float] | list[list[float]] | str | None = None
    datePublished: date | None | str = None
    isSubset: bool | None = None
    labellingLevel: str | None = None
    license: str | None = None
    numAnnotations: NonNegativeInt | None = None
    annotationsType: str | None = None
    numClasses: PositiveInt | list[PositiveInt] | None = None
    tasks: str | list[str] | None = None
    physicalSetting: str | None = None
    recordingType: str | None = None
    taxonomicClass: str | None = None
    totalAuditedDuration: NonNegativeFloat | None = None
    totalDuration: NonNegativeFloat | None = None

    @field_validator("*", mode="before")
    @classmethod
    def empty_to_zero(cls, v: Any) -> Any:
        if v == "":
            return None
        if isinstance(v, str):
            v = v.strip()
        if str(v).startswith("[") and str(v).endswith("]"):
            v = eval(v)
            return v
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

    @field_validator("isSubset", mode="before")
    @classmethod
    def turn_to_bool(cls, v):
        v = v.split("(")[0].strip()
        if v.lower() == "yes":
            return True
        if v.lower() == "no":
            return False
        return v

    # TODO: decide on a granularity level
    @field_validator("taxonomicClass", mode="before")
    @classmethod
    def get_tax_class(cls, v: str):
        v = v.lower().split("(")[0].strip()
        if len(v.split(",")) > 1:
            v = "mixed"
        return v

    @model_validator(mode="after")
    def validate_list_lengths(self):
        if isinstance(self.numClasses, list) or isinstance(self.tasks, list):
            lengths = {len(self.numClasses), len(self.tasks)}

            if len(lengths) > 1:
                raise ValueError(
                    f"numClasses and tasks must have the same length, but got {lengths}"
                )
        return self


def read_json(file_path: Path) -> dict:
    with open(file_path) as f:
        data = json.load(f)
    return data
