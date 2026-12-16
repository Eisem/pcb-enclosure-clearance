"""Register closed STEP solids to PCB coordinates and calculate solid intersections."""

from dataclasses import dataclass
from math import dist, hypot

from OCP.Bnd import Bnd_Box
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.gp import gp_Pnt, gp_Trsf

from clearance_probe import number


VOLUME_EPSILON_MM3 = 1e-7


def subtract(first, second):
    return tuple(a - b for a, b in zip(first, second))


def cross(first, second):
    x, y, z = first
    a, b, c = second
    return y * c - z * b, z * a - x * c, x * b - y * a


def dot(first, second):
    return sum(a * b for a, b in zip(first, second))


def unit(vector):
    length = hypot(*vector)
    if length <= 1e-9:
        raise ValueError('Alignment needs three distinct, non-collinear datum points')
    return tuple(value / length for value in vector)


def datum_frame(points):
    origin, second, third = points[:3]
    x_axis = unit(subtract(second, origin))
    z_axis = unit(cross(x_axis, subtract(third, origin)))
    return x_axis, cross(z_axis, x_axis), z_axis


def alignment(config):
    """Use three datum pairs to register a rigid frame, then verify every pair."""
    pairs = config['datumPairs']
    if len(pairs) < 3:
        raise ValueError('Alignment needs at least three datum pairs')
    tolerance = float(number(config['toleranceMm']))
    if tolerance <= 0:
        raise ValueError('Datum tolerance must be positive')

    source, target = ([tuple(float(number(axis)) for axis in pair[key]) for pair in pairs]
                      for key in ('cadMm', 'pcbMm'))
    if any(len(point) != 3 for point in source + target):
        raise ValueError('Each datum needs three coordinates in millimeters')
    source_axes = datum_frame(source)
    target_axes = datum_frame(target)
    rows = tuple(tuple(dot(row, column) for column in zip(*source_axes)) for row in zip(*target_axes))
    offset = subtract(target[0], tuple(dot(row, source[0]) for row in rows))
    residuals = [dist(tuple(dot(row, point) + shift for row, shift in zip(rows, offset)), expected)
                 for point, expected in zip(source, target)]
    if max(residuals) > tolerance:
        raise ValueError(f'Datum alignment error {max(residuals):.6g} mm exceeds {tolerance:.6g} mm')
    return rigid_transform(rows, offset), {
        'rotationCadToPcb': rows, 'translationMm': offset, 'toleranceMm': tolerance,
        'datumCount': len(pairs), 'datumResidualsMm': residuals, 'maxResidualMm': max(residuals),
    }


def rigid_transform(rows, offset):
    transform = gp_Trsf()
    transform.SetValues(*(value for row, shift in zip(rows, offset) for value in (*row, shift)))
    return transform


def transform_shape(shape, transform):
    return BRepBuilderAPI_Transform(shape, transform, True).Shape()


def iter_solids(shape):
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return box


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props, True)
    return props.Mass()


@dataclass(frozen=True)
class ShellSolid:
    id: str
    shape: object
    bounds: Bnd_Box


def aligned_solid(solid, name, transform):
    if not BRepCheck_Analyzer(solid).IsValid() or volume(solid) <= VOLUME_EPSILON_MM3:
        raise ValueError(f'Invalid or empty STEP solid: {name}')
    aligned = transform_shape(solid, transform)
    return ShellSolid(name, aligned, bounds(aligned))


def read_shell(path, transform):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f'Cannot read STEP file: {path}')
    reader.SetSystemLengthUnit(1.0)
    root_count = reader.NbRootsForTransfer()
    if not root_count or reader.TransferRoots() != root_count:
        raise ValueError(f'Cannot transfer every STEP root: {path}')
    imported = reader.OneShape()
    if TopExp_Explorer(imported, TopAbs_FACE, TopAbs_SOLID).More():
        raise ValueError(f'STEP contains faces outside a solid: {path}')
    result = [aligned_solid(solid, f'solid-{index:02d}', transform)
              for index, solid in enumerate(iter_solids(imported), 1)]
    if not result:
        raise ValueError(f'STEP file contains no closed solid: {path}')
    return result


def make_box(box):
    sizes = subtract(box.maximum, box.minimum)
    return BRepPrimAPI_MakeBox(gp_Pnt(*map(float, box.minimum)), *map(float, sizes)).Shape()


def common(first, second):
    overlap = BRepAlgoAPI_Common(first, second)
    if not overlap.IsDone():
        raise RuntimeError('Open CASCADE could not compute a solid intersection')
    return overlap.Shape()


def collisions(box, solids, on_hit=None):
    probe = make_box(box)
    probe_bounds = bounds(probe)
    candidates = []
    hits = []
    for solid in solids:
        if probe_bounds.IsOut(solid.bounds):
            continue
        candidates.append(solid.id)
        intersections = list(iter_solids(common(probe, solid.shape)))
        overlap = sum(volume(intersection) for intersection in intersections)
        if overlap > VOLUME_EPSILON_MM3:
            if on_hit is not None:
                on_hit(solid.id, intersections)
            hit_bounds = Bnd_Box()
            for intersection in intersections:
                hit_bounds.Add(bounds(intersection))
            hits.append({'solid': solid.id, 'overlapVolumeMm3': round(overlap, 9),
                         'minMm': [round(value, 9) for value in hit_bounds.CornerMin().Coord()],
                         'maxMm': [round(value, 9) for value in hit_bounds.CornerMax().Coord()]})
    return hits, candidates
