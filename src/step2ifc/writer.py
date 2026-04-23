"""Emit an IFC file from a translated STEP entity graph.

Uses ifcopenshell's low-level `create_entity` API so arguments pass
through verbatim — no geometric re-evaluation.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.api

from step2ifc.mapping import to_ifc
from step2ifc.parser import COMPLEX, Entity, StepModel

log = logging.getLogger(__name__)


def write(model: StepModel, out: Path, schema: str = "IFC4") -> None:
    ifc = _bootstrap_project(schema, model.length_unit)
    id_map: dict[int, ifcopenshell.entity_instance] = {}

    geom_roots: list[ifcopenshell.entity_instance] = []
    for step_id in _topological_order(model):
        entity = model.entities[step_id]
        resolved = _resolve(entity)
        if resolved is None:
            log.debug("skip #%d (%s)", step_id, entity.name)
            continue
        ifc_name, raw_args = resolved

        args = [_translate_value(v, id_map) for v in raw_args]
        try:
            inst = ifc.create_entity(ifc_name, *args)
        except Exception as exc:
            log.warning("failed to emit %s from #%d: %s", ifc_name, step_id, exc)
            continue

        id_map[step_id] = inst
        if ifc_name in _SHAPE_ROOTS:
            geom_roots.append(inst)

    _attach_geometry(ifc, geom_roots)
    ifc.write(str(out))


_SHAPE_ROOTS = {
    "IfcFacetedBrep",
    "IfcAdvancedBrep",
}
"""Concrete top-level items for an IfcShapeRepresentation of type 'Brep'.
IfcManifoldSolidBrep is abstract; IfcClosedShell is the Outer of a brep, not a
top-level shape item (the representation type for a bare shell would be
'SurfaceModel' + IfcShellBasedSurfaceModel, which we don't emit yet)."""


def _resolve(entity: Entity) -> tuple[str, tuple] | None:
    """Pick the IFC target + untranslated args for a STEP entity, or None to skip."""
    if entity.name == COMPLEX:
        return _resolve_complex(entity)
    ifc_name = to_ifc(entity.name)
    if ifc_name is None:
        return None
    raw = entity.params[1:] if _has_leading_label(entity) else entity.params
    return ifc_name, tuple(raw)


def _resolve_complex(entity: Entity) -> tuple[str, tuple] | None:
    """Route an ISO 10303-21 §12.2 complex instance to its IFC counterpart.

    STEP expresses rational B-splines as a complex of the base spline, its
    `WITH_KNOTS` specialization, and the `RATIONAL_*` mixin holding weights;
    IFC collapses these into a single entity whose args are the concatenation
    of the three sub-parts' params in that order. Unit/context complexes
    (SI_UNIT, GEOMETRIC_REPRESENTATION_CONTEXT, …) are skipped — the writer
    bootstraps its own.
    """
    parts = dict(entity.parts)
    if {"B_SPLINE_CURVE_WITH_KNOTS", "RATIONAL_B_SPLINE_CURVE"} <= parts.keys():
        return "IfcRationalBSplineCurveWithKnots", (
            *parts["B_SPLINE_CURVE"],
            *parts["B_SPLINE_CURVE_WITH_KNOTS"],
            *parts["RATIONAL_B_SPLINE_CURVE"],
        )
    if {"B_SPLINE_SURFACE_WITH_KNOTS", "RATIONAL_B_SPLINE_SURFACE"} <= parts.keys():
        return "IfcRationalBSplineSurfaceWithKnots", (
            *parts["B_SPLINE_SURFACE"],
            *parts["B_SPLINE_SURFACE_WITH_KNOTS"],
            *parts["RATIONAL_B_SPLINE_SURFACE"],
        )
    return None


def _has_leading_label(entity: Entity) -> bool:
    if not entity.params:
        return False
    first = entity.params[0]
    return isinstance(first, str) and not first.startswith("#")


def _translate_value(v, id_map):
    if isinstance(v, str) and v.startswith("#"):
        ref = int(v[1:])
        return id_map.get(ref)
    if isinstance(v, (list, tuple)):
        return [_translate_value(x, id_map) for x in v]
    return v


def _topological_order(model: StepModel) -> list[int]:
    """STEP ids ordered so every reference is emitted before its referrer."""
    visited: set[int] = set()
    order: list[int] = []

    def visit(node: int) -> None:
        if node in visited or node not in model.entities:
            return
        visited.add(node)
        for dep in _refs(model.entities[node].params):
            visit(dep)
        order.append(node)

    for eid in model.entities:
        visit(eid)
    return order


def _refs(params) -> list[int]:
    out: list[int] = []
    for p in params:
        if isinstance(p, str) and p.startswith("#"):
            out.append(int(p[1:]))
        elif isinstance(p, (list, tuple)):
            out.extend(_refs(p))
    return out


def _bootstrap_project(
    schema: str, length_unit: dict | None = None
) -> ifcopenshell.file:
    """Create minimum valid IFC shell: project, units, site, building."""
    ifc = ifcopenshell.api.run("project.create_file", version=schema)
    ifcopenshell.api.run(
        "root.create_entity",
        ifc,
        ifc_class="IfcProject",
        name="step2ifc import",
    )
    _assign_units(ifc, length_unit)
    context = ifcopenshell.api.run(
        "context.add_context", ifc, context_type="Model"
    )
    ifcopenshell.api.run(
        "context.add_context",
        ifc,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=context,
    )
    site = ifcopenshell.api.run(
        "root.create_entity", ifc, ifc_class="IfcSite", name="Site"
    )
    ifcopenshell.api.run(
        "aggregate.assign_object",
        ifc,
        products=[site],
        relating_object=ifc.by_type("IfcProject")[0],
    )
    return ifc


def _assign_units(ifc: ifcopenshell.file, length_unit: dict | None) -> None:
    """Match the STEP file's length unit so geometry scale is preserved.

    ifcopenshell's default `unit.assign_unit` (no args) sets MILLIMETRE, which
    scales a file authored in metres or inches by 1000× or 25.4× respectively
    — geometry looks tiny in viewers. So when the STEP context declares a
    length unit, create the matching IFC unit explicitly.
    """
    if length_unit is None:
        ifcopenshell.api.run("unit.assign_unit", ifc)
        return
    if length_unit["kind"] == "SI":
        length = ifcopenshell.api.run(
            "unit.add_si_unit",
            ifc,
            unit_type="LENGTHUNIT",
            prefix=length_unit.get("prefix"),
        )
    else:
        length = ifcopenshell.api.run(
            "unit.add_conversion_based_unit",
            ifc,
            name=length_unit["name"].lower(),
        )
    area = ifcopenshell.api.run(
        "unit.add_si_unit", ifc, unit_type="AREAUNIT"
    )
    volume = ifcopenshell.api.run(
        "unit.add_si_unit", ifc, unit_type="VOLUMEUNIT"
    )
    ifcopenshell.api.run(
        "unit.assign_unit", ifc, units=[length, area, volume]
    )


def _attach_geometry(
    ifc: ifcopenshell.file,
    roots: list[ifcopenshell.entity_instance],
) -> None:
    """Wrap translated geometry roots in an IfcBuildingElementProxy."""
    if not roots:
        return
    body = [
        c
        for c in ifc.by_type("IfcGeometricRepresentationSubContext")
        if c.ContextIdentifier == "Body"
    ][0]

    shape_reps = [
        ifc.create_entity(
            "IfcShapeRepresentation",
            ContextOfItems=body,
            RepresentationIdentifier="Body",
            RepresentationType="Brep",
            Items=[root],
        )
        for root in roots
    ]
    product_shape = ifc.create_entity(
        "IfcProductDefinitionShape", Representations=shape_reps
    )
    proxy = ifc.create_entity(
        "IfcBuildingElementProxy",
        GlobalId=ifcopenshell.guid.compress(uuid.uuid4().hex),
        Name="STEP body",
        Representation=product_shape,
    )
    site = ifc.by_type("IfcSite")[0]
    ifcopenshell.api.run(
        "spatial.assign_container",
        ifc,
        products=[proxy],
        relating_structure=site,
    )
