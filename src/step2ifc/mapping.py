"""STEP entity name → IFC entity name.

Both schemas descend from the same EXPRESS geometric schema, so most
geometry entities have a direct counterpart. The mapping table is the
heart of the converter — it will be extended as more STEP inputs are encountered.

Keys are UPPER_SNAKE_CASE STEP names. Values are the PascalCase IFC name
for the current target schema (IFC4 by default).
"""

from __future__ import annotations

STEP_TO_IFC: dict[str, str] = {
	# --- points, directions, vectors -------------------------------------
	"CARTESIAN_POINT": "IfcCartesianPoint",
	"DIRECTION": "IfcDirection",
	"VECTOR": "IfcVector",
	# --- placements ------------------------------------------------------
	"AXIS1_PLACEMENT": "IfcAxis1Placement",
	"AXIS2_PLACEMENT_2D": "IfcAxis2Placement2D",
	"AXIS2_PLACEMENT_3D": "IfcAxis2Placement3D",
	# --- curves ----------------------------------------------------------
	"LINE": "IfcLine",
	"CIRCLE": "IfcCircle",
	"ELLIPSE": "IfcEllipse",
	"POLYLINE": "IfcPolyline",
	"TRIMMED_CURVE": "IfcTrimmedCurve",
	"B_SPLINE_CURVE_WITH_KNOTS": "IfcBSplineCurveWithKnots",
	# RATIONAL_B_SPLINE_CURVE only appears as a part of a §12.2 complex
	# instance — handled by `_resolve_complex` in writer.py, not here.
	# --- surfaces --------------------------------------------------------
	"PLANE": "IfcPlane",
	"CYLINDRICAL_SURFACE": "IfcCylindricalSurface",
	# CONICAL_SURFACE has no direct IFC4 counterpart — skip.
	"SPHERICAL_SURFACE": "IfcSphericalSurface",
	"TOROIDAL_SURFACE": "IfcToroidalSurface",
	"B_SPLINE_SURFACE_WITH_KNOTS": "IfcBSplineSurfaceWithKnots",
	"SURFACE_OF_REVOLUTION": "IfcSurfaceOfRevolution",
	"SURFACE_OF_LINEAR_EXTRUSION": "IfcSurfaceOfLinearExtrusion",
	# --- topology --------------------------------------------------------
	"VERTEX_POINT": "IfcVertexPoint",
	"EDGE_CURVE": "IfcEdgeCurve",
	"ORIENTED_EDGE": "IfcOrientedEdge",
	"EDGE_LOOP": "IfcEdgeLoop",
	"FACE_BOUND": "IfcFaceBound",
	"FACE_OUTER_BOUND": "IfcFaceOuterBound",
	"ADVANCED_FACE": "IfcAdvancedFace",
	"FACE_SURFACE": "IfcFaceSurface",
	"CLOSED_SHELL": "IfcClosedShell",
	"OPEN_SHELL": "IfcOpenShell",
	# --- solids ----------------------------------------------------------
	# IfcManifoldSolidBrep is abstract — STEP MANIFOLD_SOLID_BREP in AP214/242
	# files wraps ADVANCED_FACE items, so IfcAdvancedBrep is the concrete target.
	# (A pure-polygon MANIFOLD_SOLID_BREP would be rare; STEP uses FACETED_BREP
	# for that case, which has its own mapping below.)
	"MANIFOLD_SOLID_BREP": "IfcAdvancedBrep",
	"FACETED_BREP": "IfcFacetedBrep",
	# ADVANCED_BREP_SHAPE_REPRESENTATION is a STEP representation *container*
	# (items + context) — IFC handles that role via IfcShapeRepresentation,
	# which `_attach_geometry` in writer.py creates.
}


def to_ifc(step_name: str) -> str | None:
	"""Return the IFC entity name for a STEP entity, or None if unmapped."""
	return STEP_TO_IFC.get(step_name.upper())
