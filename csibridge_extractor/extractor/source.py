"""Result-source interface and a fixture-replaying fake used by tests."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Protocol

from .targets import ModelLists

TABLE_COLUMNS = {
    "frame": ["Frame", "Station", "OutputCase", "CaseType", "StepType", "P", "V2", "V3", "T",
              "M2", "M3", "FrameElem", "ElemStation"],
    "joint": ["Joint", "OutputCase", "CaseType", "StepType", "F1", "F2", "F3", "M1", "M2", "M3"],
    "disp": ["Joint", "OutputCase", "CaseType", "StepType", "U1", "U2", "U3", "R1", "R2", "R3"],
    # "Element Stresses - Frames": one row per station and cross-section stress point (X2, X3 from the centroid).
    # The table's IsS11Max ... IsSVMMin flags are not extracted.
    "stress": ["Frame", "Station", "OutputCase", "CaseType", "StepType", "Point", "X2", "X3",
               "S11", "S12", "S13", "SMax", "SMin", "SVM", "FrameElem", "ElemStation"],
}
# Tables whose objects are frames (the others are joints)
FRAME_TABLES = ("frame", "stress")
# index of the OutputCase column per table
_CASE_COL = {"frame": 2, "joint": 1, "disp": 1, "stress": 2}
# "multiple" = CSiBridge "Multiple Values If Possible" (step-by-step results of multi-step cases / combos)
MODES = ("envelope", "correspondence", "multiple")
# Extra columns of the "multiple" mode, inserted after StepType (unitless in CSiBridge).
STEP_COLUMNS = ["StepNum", "StepLabel"]


def columns(table: str, mode: str) -> list[str]:
    cols = list(TABLE_COLUMNS[table])
    if mode == "multiple":
        i = cols.index("StepType") + 1
        cols[i:i] = STEP_COLUMNS
    return cols


def mode_units(table: str, mode: str, units: list[str]) -> list[str]:
    """Expand a units row of TABLE_COLUMNS[table] to columns(table, mode)."""
    units = list(units)
    if mode == "multiple" and len(units) == len(TABLE_COLUMNS[table]):
        i = TABLE_COLUMNS[table].index("StepType") + 1
        units[i:i] = [""] * len(STEP_COLUMNS)
    return units


class SourceError(Exception):
    """A results source could not provide the requested rows."""


@dataclass
class ModelInfo:
    file: str
    version: str
    units: dict
    analysed: bool


@dataclass
class CaseInfo:
    name: str
    kind: str  # "case" | "combo"
    type: str
    has_results: bool


class ResultSource(Protocol):
    # max objects per iter_rows call (None = all objects in one call)
    batch_objects: int | None

    def model_info(self) -> ModelInfo: ...
    def list_cases(self) -> list[CaseInfo]: ...
    def model_lists(self) -> ModelLists: ...
    def units_row(self, table: str) -> list[str]: ...
    # rows follow columns(table, mode)
    def iter_rows(self, table: str, mode: str, cases: list[str], objects: list[str]) -> Iterator[tuple]: ...
    def notes(self) -> list[str]: ...
    def close(self) -> None: ...


class FakeSource:
    """Replays a JSON fixture; rows are returned exactly as stored, in fixture order."""

    def __init__(self, fixture_path, batch_objects: int | None = None):
        self.batch_objects = batch_objects
        with open(Path(fixture_path), encoding="utf-8") as fh:
            self._d = json.load(fh)
        self.closed = False

    def model_info(self) -> ModelInfo:
        m = self._d["model"]
        return ModelInfo(m["file"], m["version"], dict(m["units"]), bool(m["analysed"]))

    def list_cases(self) -> list[CaseInfo]:
        return [CaseInfo(c["name"], c["kind"], c["type"], bool(c["has_results"])) for c in self._d["cases"]]

    def model_lists(self) -> ModelLists:
        l = self._d["lists"]
        return ModelLists(
            frames=set(l["frames"]), joints=set(l["joints"]),
            groups={g: (set(v["frames"]), set(v["joints"])) for g, v in l["groups"].items()})

    def units_row(self, table: str) -> list[str]:
        return list(self._d["units_rows"][table])

    def iter_rows(self, table: str, mode: str, cases: list[str], objects: list[str]) -> Iterator[tuple]:
        if table not in TABLE_COLUMNS:
            raise SourceError(f"unknown table {table!r}")
        if mode not in MODES:
            raise SourceError(f"unknown mode {mode!r}")
        case_set, obj_set = set(cases), set(objects)
        ci = _CASE_COL[table]
        for row in self._d["tables"][table].get(mode, []):
            if row[ci] in case_set and row[0] in obj_set:
                yield tuple(row)

    # In-memory stand-ins for the CSiBridge group calls (extractor/groups.py); nothing is written to disk.
    def group_names(self) -> list[str]:
        return list(self._d["lists"]["groups"])

    def joint_names(self) -> list[str]:
        return list(self._d["lists"]["joints"])

    def group_items(self, name) -> list[tuple]:
        g = self._d["lists"]["groups"][name]
        return [(2, f) for f in g["frames"]] + [(1, j) for j in g["joints"]]

    def model_locked(self) -> bool:
        return bool(self._d["model"]["analysed"])

    def case_status(self) -> dict:
        return {c["name"]: 4 if c["has_results"] else 1 for c in self._d["cases"]}

    def create_group(self, name) -> None:
        self._d["lists"]["groups"][name] = {"frames": [], "joints": []}

    def assign_joint(self, joint, group) -> None:
        self._d["lists"]["groups"][group]["joints"].append(joint)

    def unassign_joint(self, joint, group) -> None:
        self._d["lists"]["groups"][group]["joints"].remove(joint)

    def delete_group(self, name) -> None:
        del self._d["lists"]["groups"][name]

    def edit_joint_group(self, action: str, name: str, joints: list[str]):
        from .groups import edit_joint_group
        return edit_joint_group(self, action, name, joints)

    def notes(self) -> list[str]:
        return list(self._d.get("notes", []))

    def close(self) -> None:
        self.closed = True
