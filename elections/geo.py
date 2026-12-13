"""Geometric overlap helpers for riding boundaries.

A riding is a "predecessor" of another purely by geography: if a riding is
retired (is_active=False) and its last-drawn shape overlaps at all with a
*different* riding's shape, the retired one is a predecessor of the active
one. This is distinct from a riding's boundary simply being redrawn for a
later election - that stays the same Riding row with a new RidingBoundary
version, and never touches the predecessor relationship at all, since the
overlap check below always excludes a riding from being its own predecessor.
"""


def boundaries_intersect(geom_a, geom_b):
    """True if two GeoJSON Polygon/MultiPolygon geometries share any area or
    border. Missing or invalid geometries are treated as non-overlapping
    rather than raising, since boundary data is hand-drawn and may be messy."""
    if not geom_a or not geom_b:
        return False

    from shapely.errors import ShapelyError
    from shapely.geometry import shape

    try:
        shape_a = shape(geom_a)
        shape_b = shape(geom_b)
        if not shape_a.is_valid:
            shape_a = shape_a.buffer(0)
        if not shape_b.is_valid:
            shape_b = shape_b.buffer(0)
        return shape_a.intersects(shape_b)
    except (ShapelyError, ValueError, AttributeError):
        return False


def find_overlapping_predecessors(riding, boundary_geojson):
    """Ridings marked inactive, other than `riding` itself, whose most
    recently drawn boundary overlaps `boundary_geojson` at all. These are
    the auto-detected predecessor candidates for `riding`."""
    from elections.models import RidingBoundary
    from forum.models import Riding

    candidates = []
    inactive_ridings = Riding.objects.filter(is_active=False).exclude(pk=riding.pk)
    for other in inactive_ridings:
        other_boundary = (
            RidingBoundary.objects.filter(riding=other)
            .order_by('-effective_election__election_date')
            .first()
        )
        if other_boundary and boundaries_intersect(boundary_geojson, other_boundary.boundary):
            candidates.append(other)
    return candidates
