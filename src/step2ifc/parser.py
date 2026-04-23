"""Read a STEP (ISO 10303-21) file into an in-memory entity graph.

No geometric evaluation — we treat the file as pure entity data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from steputils import p21


COMPLEX = "__COMPLEX__"
"""Sentinel `Entity.name` for ISO 10303-21 §12.2 complex instances — a single
`#N = ( T1(...) T2(...) ... )` whose sub-parts live on `Entity.parts`."""


@dataclass(frozen=True)
class Entity:
    """One STEP instance, e.g. `#12 = CARTESIAN_POINT('',(0.,0.,0.))`.

    For complex instances, `name` is `COMPLEX` and `parts` holds the
    sub-entities as `(name, params)` pairs; `params` is a flattened
    concatenation so ref-walking works without special-casing.
    """

    id: int
    name: str
    params: tuple
    parts: tuple[tuple[str, tuple], ...] = field(default_factory=tuple)


@dataclass
class StepModel:
    entities: dict[int, Entity]
    header: dict
    length_unit: dict | None = None
    """Length unit declared in the file's GEOMETRIC_REPRESENTATION_CONTEXT.
    Shape: `{"kind": "SI", "prefix": str|None}` (SI metre, optional prefix like
    "MILLI") or `{"kind": "CONV", "name": str}` (named, e.g. "INCH"). None if
    the file has no context — the writer falls back to a default."""

    def of_type(self, name: str) -> list[Entity]:
        return [e for e in self.entities.values() if e.name == name]


def load(path: Path) -> StepModel:
    stepfile = p21.readfile(str(path))
    entities: dict[int, Entity] = {}
    for section in stepfile.data:
        for ref, instance in section.instances.items():
            eid = _ref_to_int(ref)
            entities[eid] = _to_entity(eid, instance)
    header = _header_dict(stepfile.header)
    return StepModel(
        entities=entities,
        header=header,
        length_unit=_extract_length_unit(entities),
    )


def _extract_length_unit(entities: dict[int, Entity]) -> dict | None:
    """Find the file's LENGTH_UNIT via any GLOBAL_UNIT_ASSIGNED_CONTEXT.

    STEP unit contexts are always complex instances — the context carries a
    list of length/angle/solid-angle unit refs, each itself a complex of
    LENGTH_UNIT + (SI_UNIT | CONVERSION_BASED_UNIT) + NAMED_UNIT. We walk in
    and pull the one that's a LENGTH_UNIT.
    """
    for e in entities.values():
        if e.name != COMPLEX:
            continue
        parts = dict(e.parts)
        assigned = parts.get("GLOBAL_UNIT_ASSIGNED_CONTEXT")
        if not assigned:
            continue
        for unit_ref in assigned[0]:
            desc = _describe_unit(entities.get(_ref_to_int(unit_ref)))
            if desc is not None:
                return desc
    return None


def _describe_unit(unit: "Entity | None") -> dict | None:
    if unit is None or unit.name != COMPLEX:
        return None
    parts = dict(unit.parts)
    if "LENGTH_UNIT" not in parts:
        return None
    if "SI_UNIT" in parts:
        # SI_UNIT(prefix, name) — IFC SI length unit is always METRE-based.
        return {"kind": "SI", "prefix": parts["SI_UNIT"][0]}
    if "CONVERSION_BASED_UNIT" in parts:
        # CONVERSION_BASED_UNIT(name, measure_ref) — e.g. 'INCH'.
        return {"kind": "CONV", "name": parts["CONVERSION_BASED_UNIT"][0]}
    return None


def _to_entity(eid: int, instance) -> Entity:
    if isinstance(instance, p21.ComplexEntityInstance):
        parts = tuple(
            (e.name.upper(), _normalize(e.params)) for e in instance.entities
        )
        flat_params = tuple(p for _, params in parts for p in params)
        return Entity(id=eid, name=COMPLEX, params=flat_params, parts=parts)
    entity = instance.entity
    return Entity(
        id=eid, name=entity.name.upper(), params=_normalize(entity.params)
    )


def _normalize(params) -> tuple:
    """Convert STEP SPF value types to plain Python — downstream doesn't know steputils.

    - `.T.`/`.F.`/`.U.` -> True/False/None (STEP BOOLEAN/LOGICAL)
    - `.FOO.` -> `'FOO'` (STEP ENUMERATION, dots stripped)
    - `$`/`*` -> None (unset optional / derived)
    - `TYPENAME(value)` -> value (typed param unwrapped; IFC infers type from context)
    - References `#N` kept as-is (the writer resolves them against `id_map`)
    """
    return tuple(_normalize_value(v) for v in params)


def _normalize_value(v):
    if isinstance(v, p21.Enumeration):
        token = v.strip(".")
        if token == "T":
            return True
        if token == "F":
            return False
        if token == "U":
            return None
        return token
    if isinstance(v, p21.UnsetParameter):
        return None
    if isinstance(v, p21.TypedParameter):
        return _normalize_value(v.param)
    if isinstance(v, (list, tuple)):
        return tuple(_normalize_value(x) for x in v)
    return v


def _ref_to_int(ref: str) -> int:
    return int(ref.lstrip("#"))


def _header_dict(header) -> dict:
    return {name: tuple(ent.params) for name, ent in header.entities.items()}
