import io
import json
import os
import random
import re
import tarfile
import time
import urllib.parse
import urllib.request
import warnings
import zipfile
from collections.abc import Callable
from pathlib import Path

import pandas as pd

# Small metadata files (and the Xeno-canto lookup cache) are stored here.
CACHE_DIR = Path(__file__).parent / "coordinates_cache"
USER_AGENT = "bioacoustics-datasets-review/1.0"

ZENODO = "https://zenodo.org/api/records/{record}/files/{file}/content"
XC_PAGE_COORDINATES = re.compile(r"<td>(Latitude|Longitude)</td><td>([^<]*)</td>")

Coordinates = list[float] | list[list[float]] | None


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def _open_url(url: str, headers: dict | None = None, method: str = "GET"):
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, **(headers or {})}, method=method
    )
    return urllib.request.urlopen(request, timeout=120)


def _download(url: str, filename: str) -> Path:
    """Download `url` to CACHE_DIR/filename, unless it is already there."""
    path = CACHE_DIR / filename
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {url} -> {path}")
        with _open_url(url) as response:
            tmp_path = path.with_suffix(path.suffix + ".part")
            tmp_path.write_bytes(response.read())
            tmp_path.rename(path)
    return path


class _HttpRangeFile(io.RawIOBase):
    """Read-only file object over HTTP range requests.

    Lets `zipfile` read the central directory of a remote zip (i.e. list the
    file names) without downloading the whole (multi-GB) archive.
    """

    def __init__(self, url: str):
        self.url = url
        self.pos = 0
        with _open_url(url, method="HEAD") as response:
            self.size = int(response.headers["Content-Length"])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def readinto(self, buffer) -> int:
        n = min(len(buffer), self.size - self.pos)
        if n <= 0:
            return 0
        headers = {"Range": f"bytes={self.pos}-{self.pos + n - 1}"}
        with _open_url(self.url, headers=headers) as response:
            data = response.read()
        buffer[: len(data)] = data
        self.pos += len(data)
        return len(data)


def _list_remote_zip(url: str, cache_name: str) -> list[str]:
    """List the member names of a remote zip archive (cached as a text file)."""
    cache_path = CACHE_DIR / cache_name
    if cache_path.exists():
        return cache_path.read_text().splitlines()
    print(f"Listing remote zip {url}")
    remote = io.BufferedReader(_HttpRangeFile(url), buffer_size=1 << 20)
    with zipfile.ZipFile(remote) as archive:
        names = archive.namelist()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text("\n".join(names))
    return names


def _to_coordinates(lat, lon, decimals: int) -> Coordinates:
    """Round, drop invalid values and deduplicate coordinates.

    Returns [lat, lon] for a single location, [[lat, lon], ...] otherwise,
    which is the same format as the `coordinates` column of the datasets.
    """
    coords = pd.DataFrame(
        {
            "lat": pd.to_numeric(pd.Series(lat), errors="coerce").to_numpy(),
            "lon": pd.to_numeric(pd.Series(lon), errors="coerce").to_numpy(),
        }
    ).dropna()
    coords = coords[
        coords["lat"].between(-90, 90)
        & coords["lon"].between(-180, 180)
        & ~((coords["lat"] == 0) & (coords["lon"] == 0))
    ]
    coords = coords.round(decimals).drop_duplicates()
    pairs = coords.values.tolist()
    if not pairs:
        return None
    return pairs[0] if len(pairs) == 1 else pairs


def _sample(ids: list[str], max_ids: int | None, seed: int = 0) -> list[str]:
    ids = sorted(set(ids), key=int)
    if max_ids is not None and len(ids) > max_ids:
        ids = random.Random(seed).sample(ids, max_ids)
    return ids


def _xeno_canto_coordinates(xc_ids: list[str], sleep: float = 0) -> pd.DataFrame:
    """Get the coordinates of Xeno-canto recordings from their catalogue numbers.

    Uses the Xeno-canto API v3 if the environment variable XC_API_KEY is set
    (free key: https://xeno-canto.org/account), otherwise reads the public
    recording page. Results are cached in CACHE_DIR/xeno_canto_coordinates.json.
    Recordings that were deleted or whose location is hidden get NaN.
    """
    cache_path = CACHE_DIR / "xeno_canto_coordinates.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    api_key = os.environ.get("XC_API_KEY")
    to_fetch = [i for i in xc_ids if i not in cache]
    if to_fetch:
        print(f"Looking up {len(to_fetch)} Xeno-canto recordings (~{len(to_fetch) * sleep / 60:.0f} min)")

    try:
        for n, xc_id in enumerate(to_fetch):
            lat = lon = None
            try:
                if api_key:
                    url = "https://xeno-canto.org/api/3/recordings?" + urllib.parse.urlencode(
                        {"query": f"nr:{xc_id}", "key": api_key}
                    )
                    with _open_url(url) as response:
                        recordings = json.load(response).get("recordings", [])
                    if recordings:
                        lat = recordings[0].get("lat")
                        lon = recordings[0].get("lon", recordings[0].get("lng"))
                else:
                    with _open_url(f"https://xeno-canto.org/{xc_id}") as response:
                        page = response.read().decode("utf-8", "replace")
                    values = dict(XC_PAGE_COORDINATES.findall(page))
                    lat, lon = values.get("Latitude"), values.get("Longitude")
                lat = float(lat) if lat not in (None, "") else None
                lon = float(lon) if lon not in (None, "") else None
            except (urllib.error.URLError, ValueError) as error:
                print(f"  XC{xc_id}: {error}")
            cache[xc_id] = [lat, lon] if lat is not None and lon is not None else None
            if n % 50 == 49:
                cache_path.write_text(json.dumps(cache))
                print(f"  {n + 1}/{len(to_fetch)}")
            time.sleep(sleep)
    finally:
        if to_fetch:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache))

    return pd.DataFrame(
        [(i, *(cache[i] or (None, None))) for i in xc_ids],
        columns=["xc_id", "lat", "lon"],
    )


# ---------------------------------------------------------------------------
# Datasets whose coordinates are in a metadata file
# ---------------------------------------------------------------------------
def _picidae(decimals, max_xc):
    # No metadata file: the Xeno-canto IDs are in the file names of the zip.
    names = _list_remote_zip(
        ZENODO.format(record=574438, file="PicidaeDataset.zip"), "picidae_zip_names.txt"
    )
    ids = [m.group(1) for n in names if (m := re.search(r"XC(\d+)-", n))]
    xc = _xeno_canto_coordinates(_sample(ids, max_xc))
    return _to_coordinates(xc["lat"], xc["lon"], decimals), "Xeno-canto recording locations"


def _wabad(decimals, max_xc):
    # The latest version of the record (20513304) has one row per site.
    path = _download(ZENODO.format(record=20513304, file="Metadata.csv"), "wabad_metadata.csv")
    # A free-text data dictionary is appended after the table: skip those lines.
    df = pd.read_csv(path, encoding="latin-1", engine="python", on_bad_lines="skip")
    return _to_coordinates(df["Latitude"], df["Longitude"], decimals), "Recording sites (Metadata.csv)"


def _arctic_bird_sounds(decimals, max_xc):
    path = _download("https://osf.io/download/qwd3c/", "arctic_site_infos.csv")
    df = pd.read_csv(path)
    return (
        _to_coordinates(df["decimal_latitude"], df["decimal_longitude"], decimals),
        "Recording plots (DataS1/site_infos.csv)",
    )


def _seabad(decimals, max_xc):
    # Positive clips are named xc{XC_ID}_{quality}_{onset}.wav. The 4 GB zip is
    # only listed, not downloaded. Negative (no bird) clips are not geolocated.
    names = _list_remote_zip(ZENODO.format(record=18290494, file="mybad.zip"), "seabad_zip_names.txt")
    ids = [m.group(1) for n in names if "/positive/" in n and (m := re.search(r"xc(\d+)_", n))]
    xc = _xeno_canto_coordinates(_sample(ids, max_xc))
    note = "Xeno-canto locations of the positive clips"
    if max_xc is not None and len(set(ids)) > max_xc:
        note += f" (random sample of {max_xc} of {len(set(ids))} recordings)"
    return _to_coordinates(xc["lat"], xc["lon"], decimals), note


# Site_008 (T38N R11W, Mount Diablo meridian) is missing from the BLM layer:
# approximated from the township just north of it.
_PLSS_FALLBACK = {"CA210380N0110W0": (41.15, -123.10)}


def _avian_dawn_chorus(decimals, max_xc):
    """Convert the US PLSS township/range of each recording to lat/lon."""
    path = _download(
        ZENODO.format(record=8047850, file="environmental_characteristics.csv"),
        "avian_dawn_chorus_environmental_characteristics.csv",
    )
    df = pd.read_csv(path)

    def plss_id(state: str, township_range: str, site: str) -> str:
        # e.g. "T02N R07E", "T19S R5.5E"
        t, t_dir, r, half, r_dir = re.match(
            r"T(\d+)([NS]) R(\d+)(\.5)?([EW])$", township_range.strip()
        ).groups()
        # Meridians: Willamette (33) for OR/WA; in CA, Mount Diablo (21) for
        # Site_008-009 and Humboldt (15) for the others.
        if state in ("OR", "WA"):
            meridian = "33"
        elif site in ("Site_008", "Site_009"):
            meridian = "21"
        else:
            meridian = "15"
        return f"{state}{meridian}{int(t):03d}0{t_dir}{int(r):03d}{'2' if half else '0'}{r_dir}0"

    df["plss_id"] = [
        plss_id(s, tr, site) for s, tr, site in zip(df["state"], df["township_range"], df["site"])
    ]

    cache_path = CACHE_DIR / "avian_dawn_chorus_township_centroids.json"
    centroids = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    ids = sorted(set(df["plss_id"]) - set(centroids))
    for i in range(0, len(ids), 50):
        where = "PLSSID IN (" + ",".join(f"'{x}'" for x in ids[i : i + 50]) + ")"
        url = (
            "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/1/query?"
            + urllib.parse.urlencode(
                {"where": where, "outFields": "PLSSID", "returnGeometry": "true", "outSR": 4326, "f": "json"}
            )
        )
        with _open_url(url) as response:
            features = json.load(response)["features"]
        for feature in features:
            # Mean of the polygon vertices: good enough for a ~10x10 km township.
            points = [p for ring in feature["geometry"]["rings"] for p in ring]
            centroids[feature["attributes"]["PLSSID"]] = (
                sum(p[1] for p in points) / len(points),
                sum(p[0] for p in points) / len(points),
            )
    centroids.update({k: v for k, v in _PLSS_FALLBACK.items() if k not in centroids})
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(centroids))

    missing = set(df["plss_id"]) - set(centroids)
    if missing:
        warnings.warn(f"Avian Dawn Chorus: townships not found: {sorted(missing)}")
    lat = df["plss_id"].map(lambda x: centroids.get(x, (None, None))[0])
    lon = df["plss_id"].map(lambda x: centroids.get(x, (None, None))[1])
    return _to_coordinates(lat, lon, decimals), "Township (PLSS) centroids, ~10 km precision"


def _ecosoundset(decimals, max_xc):
    # Only 4,846 of the 11,224 recordings have coordinates (the others only
    # have country/region/commune). online_recordings_metadata.csv (links to
    # XC/iNaturalist recordings) is a separate list and is not used here.
    path = _download(
        ZENODO.format(record=18636037, file="recording_metadata.csv"), "ecosoundset_recording_metadata.csv"
    )
    df = pd.read_csv(path, low_memory=False)
    return (
        _to_coordinates(df["latitude"], df["longitude"], decimals),
        "Recording locations (recordings with coordinates only)",
    )


def _inat_sounds(decimals, max_xc):
    url = "https://ml-inat-competition-datasets.s3.amazonaws.com/sounds/2024/{split}.json.tar.gz"
    lats, lons = [], []
    for split in ("train", "val", "test"):
        path = _download(url.format(split=split), f"inat_sounds_2024_{split}.json.tar.gz")
        with tarfile.open(path) as tar:
            member = next(m for m in tar.getmembers() if m.name.endswith(".json"))
            audio = json.load(tar.extractfile(member))["audio"]
        lats += [a.get("latitude") for a in audio]
        lons += [a.get("longitude") for a in audio]
    return _to_coordinates(lats, lons, decimals), "iNaturalist observation locations"


def _cbi(decimals, max_xc, train_csv: Path | None = None):
    # Kaggle requires a login: download train.csv manually with
    #   kaggle competitions download -c birdsong-recognition -f train.csv
    path = train_csv or CACHE_DIR / "cbi_train.csv"
    if not path.exists():
        warnings.warn(f"CBI: {path} not found, download train.csv from Kaggle (birdsong-recognition)")
        return None, "train.csv from Kaggle needed"
    # Kaggle serves the file zipped. latitude/longitude may be "Not specified" -> NaN
    df = pd.read_csv(path, compression="zip" if zipfile.is_zipfile(path) else None)
    return _to_coordinates(df["latitude"], df["longitude"], decimals), "Xeno-canto locations (train.csv)"


def _xc_22_species(decimals, max_xc):
    # The metadata CSV lists all 3,500 quality-A candidates: keep only the
    # recordings that have an annotation file (XC ID in the file name).
    meta = _download(
        ZENODO.format(record=7828148, file="Xenocanto_metadata_qualityA_selection.csv"),
        "xc22_metadata.csv",
    )
    annotations = _download(ZENODO.format(record=7828148, file="Annotation.zip"), "xc22_annotation.zip")
    with zipfile.ZipFile(annotations) as archive:
        ids = {int(m.group(1)) for n in archive.namelist() if (m := re.search(r"_XC(\d+)_", n))}
    df = pd.read_csv(meta, sep=";")
    df = df[df["id"].isin(ids)]
    return _to_coordinates(df["lat"], df["lng"], decimals), "Xeno-canto locations of annotated recordings"


_FRANCE_CENTROID = [46.6, 2.4]


def _nbm(decimals, max_xc):
    path = _download(ZENODO.format(record=17573913, file="metadata.csv"), "nbm_metadata.csv")
    df = pd.read_csv(path, sep=";", encoding="latin-1")
    # XC files are named species#XCID; NBM-Orig. recordings: France, no location.
    ids = df.loc[df["src"] == "XC", "filename"].str.split("#").str[1].tolist()
    xc = _xeno_canto_coordinates(_sample(ids, max_xc))
    lat, lon = xc["lat"].tolist(), xc["lon"].tolist()
    if (df["src"] != "XC").any():
        lat.append(_FRANCE_CENTROID[0])
        lon.append(_FRANCE_CENTROID[1])
    return (
        _to_coordinates(lat, lon, decimals),
        "Xeno-canto locations + France centroid for NBM recordings (approximate)",
    )


def _ceb(decimals, max_xc):
    lats, lons = [], []
    for file in ("train_soundscape.csv", "test_soundscape.csv"):
        df = pd.read_csv(_download(ZENODO.format(record=21821133, file=file), f"ceb_{file}"))
        lats += df["lat"].tolist()
        lons += df["long"].tolist()
    # Focal recordings from Xeno-canto have no lat/long in the file.
    xc_df = pd.read_csv(
        _download(ZENODO.format(record=21821133, file="train_xenocanto.csv"), "ceb_train_xenocanto.csv")
    )
    xc_ids = xc_df["xc_id"].dropna().astype(str).str.extract(r"(\d+)")[0].dropna().tolist()
    xc = _xeno_canto_coordinates(_sample(xc_ids, max_xc))
    lats += xc["lat"].tolist()
    lons += xc["lon"].tolist()
    return (
        _to_coordinates(lats, lons, decimals),
        "Soundscape sites (rounded to whole degrees) + Xeno-canto locations",
    )


def _chiroset_europe(decimals, max_xc):
    path = _download(
        ZENODO.format(record=20773227, file="ChirosetEurope_manifest_v1.csv"), "chiroset_europe_manifest.csv"
    )
    df = pd.read_csv(path, low_memory=False)
    return _to_coordinates(df["latitude"], df["longitude"], decimals), "Recording locations (manifest)"


def _indian_fauna(record: int, file: str) -> Callable:
    def get(decimals, max_xc):
        df = pd.read_csv(_download(ZENODO.format(record=record, file=file), f"indian_fauna_{file}"))
        return _to_coordinates(df["latitude"], df["longitude"], decimals), f"Recording locations ({file})"

    return get


def _iberian_steppe_birds(decimals, max_xc):
    # Locations of threatened species are generalised by the source archives
    # and missing from the file.
    df = pd.read_csv(_download(ZENODO.format(record=22251749, file="metadata.csv"), "iberian_metadata.csv"))
    return _to_coordinates(df["latitude"], df["longitude"], decimals), "Source recording locations (metadata.csv)"


def _my_garden_bird(decimals, max_xc):
    path = _download(
        ZENODO.format(record=20306877, file="mygardenbird_metadata.zip"), "mygardenbird_metadata.zip"
    )
    with zipfile.ZipFile(path) as archive:
        member = next(n for n in archive.namelist() if n.endswith("recordings.csv"))
        df = pd.read_csv(archive.open(member))
    # Fill the recordings without coordinates with a Xeno-canto lookup.
    missing = df["latitude"].isna() | df["longitude"].isna()
    ids = df.loc[missing, "source_id"].astype(str).str.extract(r"(\d+)")[0].dropna().tolist()
    xc = _xeno_canto_coordinates(_sample(ids, max_xc))
    lat = df.loc[~missing, "latitude"].tolist() + xc["lat"].tolist()
    lon = df.loc[~missing, "longitude"].tolist() + xc["lon"].tolist()
    return _to_coordinates(lat, lon, decimals), "Xeno-canto locations (recordings.csv + XC lookup)"


# ---------------------------------------------------------------------------
# Datasets without published coordinates: locations from the paper / record
# ---------------------------------------------------------------------------
APPROXIMATE_COORDINATES: dict[str, tuple[Coordinates, str]] = {
    "DB3V": (
        [[40.0, -115.0], [38.0, -95.0], [38.0, -80.0]],
        (
            "Approximate centroids of the 3 US regions (Western Cordillera, Interior Plains, "
            "Eastern Highlands). Exact XC IDs are only in the 1.9 GB db3v.rar"
        ),
    ),
    "Warblrb10k": ([54.0, -2.0], "Approximate centre of Great Britain (no location metadata)"),
    "NABat Machine Learning": (
        [40.0, -98.0],
        "Approximate centre of the contiguous US (locations only as NABat grid cells inside the WAV files)",
    ),
    "Buzzfindr dataset": (
        [[48.5, -84.0], [43.7, -79.6]],
        "Approximate: northern Ontario sites and southern Ontario urban parks (exact sites withheld)",
    ),
    "AviaNZ dataset": (
        [
            [-36.8667, 175.1833],  # Ponui Island (brown kiwi, morepork)
            [-44.98, 168.02],  # Eglinton Valley, Fiordland (morepork)
            [-39.30, 174.06],  # Taranaki (morepork)
            [-46.77, 167.64],  # Whenua Hou / Codfish Island (kakapo)
        ],
        "Sites from file names and the PhD thesis; fantail/saddleback site unknown",
    ),
    "Hainan gibbon calls from three social groups": (
        [19.08, 109.15],
        "Approximate: Bawangling National Nature Reserve, Hainan",
    ),
    "UFRGS": ([-30.07, -51.12], "UFRGS insectary, Porto Alegre, Brazil (approximate)"),
    "Abuzz": (
        [
            [37.17, -122.22],  # Big Basin Redwoods State Park, CA
            [37.40, -122.24],  # Jasper Ridge Biological Preserve, CA
            [37.77, -122.42],  # San Francisco
            [37.44, -122.14],  # Palo Alto
            [-21.26, 47.42],  # Ranomafana, Madagascar
            # [33.80, -84.33],  # CDC Atlanta (lab colonies)
            # [37.43, -122.17],  # Stanford (lab colonies)
            # [37.87, -122.26],  # UC Berkeley (lab colonies)
            # [38.54, -121.75],  # UC Davis (lab colonies)
            # [32.60, -85.49],  # Auburn University (lab colonies)
        ],
        "Approximate field and lab sites from the paper's Methods",
    ),
    "Eurasian tree sparrow": (
        [[38.62, 103.08], [35.94, 103.31], [36.5, 103.6]],
        "Approximate: Minqin, Liujiaxia, and central Gansu for the 4 sites that could not be located",
    ),
}

COORDINATES_GETTERS: dict[str, Callable] = {
    "PicidaeDataset": _picidae,
    "WABAD": _wabad,
    "ArcticBirdSounds": _arctic_bird_sounds,
    "SEABAD": _seabad,
    "Avian Dawn Chorus": _avian_dawn_chorus,
    "ECOSoundSet": _ecosoundset,
    "INatSounds": _inat_sounds,
    "Cornell Bird Identification (CBI)": _cbi,
    "XC 22 species": _xc_22_species,
    "NBM": _nbm,
    "CEB": _ceb,
    "ChirosetEurope": _chiroset_europe,
    "Indian Fauna (strong labels)": _indian_fauna(23337378, "type_A_metadata.csv"),
    "Indian Fauna (weak labels)": _indian_fauna(23278356, "type_B_metadata.csv"),
    "Iberian steppe birds": _iberian_steppe_birds,
    "MyGardenBird": _my_garden_bird,
}


def get_missing_geographical_coordinates(
    df_missing_coords: pd.DataFrame,
    decimals: int = 2,
    max_xc_lookups_per_dataset: int | None = 500,
) -> pd.DataFrame:
    """
    Get the geographical coordinates of datasets that are missing them.

    Coordinates come from the dataset metadata files (small files downloaded to
    CACHE_DIR), from Xeno-canto lookups of the recordings' catalogue numbers, or,
    when nothing is published, from the sites described in the paper/record
    (see APPROXIMATE_COORDINATES).

    Args:
        df_missing_coords (pd.DataFrame): DataFrame containing datasets with missing geographical coordinates.
        decimals (int): Coordinates are rounded to this number of decimals and deduplicated
            (2 decimals ~ 1 km).
        max_xc_lookups_per_dataset (int | None): Maximum number of Xeno-canto recordings looked up per
            dataset (randomly sampled, ~1 s per recording the first time). None looks up all of them.

    Returns:
        pd.DataFrame: Copy of df_missing_coords with the `coordinates` column filled ([lat, lon] or
            [[lat, lon], ...]) and a `coordinatesNote` column describing where the coordinates come from.
    """
    df = df_missing_coords.copy()
    df["coordinates"] = df["coordinates"].astype(object)
    df["coordinatesNote"] = None

    for index, name in df["name"].items():
        coords, note = None, "No method to find the coordinates"
        try:
            if name in APPROXIMATE_COORDINATES:
                coords, note = APPROXIMATE_COORDINATES[name]
            elif name in COORDINATES_GETTERS:
                coords, note = COORDINATES_GETTERS[name](decimals, max_xc_lookups_per_dataset)
            else:
                warnings.warn(f"{name}: no method to find the coordinates")
        except Exception as error:  # keep going with the other datasets
            warnings.warn(f"{name}: failed to get the coordinates ({error!r})")
            note = f"Error: {error!r}"
        n_locations = 0 if coords is None else (1 if not isinstance(coords[0], list) else len(coords))
        print(f"{name}: {n_locations} location(s)")
        df.at[index, "coordinates"] = coords
        df.at[index, "coordinatesNote"] = note

    return df
