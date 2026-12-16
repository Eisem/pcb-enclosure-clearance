"""Generate both digital enclosure revisions in a deliberately different CAD frame."""

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from clearance_probe import Box, ROOT, load_json
from step_geometry import make_box, rigid_transform, transform_shape


def block(minimum, maximum):
    return make_box(Box.from_json({'minMm': minimum, 'maxMm': maximum}))


def write_step(path, parts, transform):
    writer = STEPControl_Writer()
    for part in parts:
        if writer.Transfer(transform_shape(part, transform), STEPControl_AsIs) != IFSelect_RetDone:
            raise RuntimeError(f'Cannot transfer enclosure solid for {path}')
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError(f'Cannot write {path}')


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    # The input of the checker is the resulting STEP, not this fixture recipe.
    fixture = load_json(ROOT / 'side-fixture.json')
    parts = [make_box(Box.from_json(item)) for item in fixture['obstacles']]
    gate = block([48, -4, 0], [62, -2, 10])
    axis = gp_Ax2(gp_Pnt(54.61, -5, 4), gp_Dir(0, 1, 0))
    bore = BRepPrimAPI_MakeCylinder(axis, 4.25, 5).Shape()
    drilled_gate = BRepAlgoAPI_Cut(gate, bore)
    if not drilled_gate.IsDone():
        raise RuntimeError('Could not cut the service port into the enclosure')
    parts.append(drilled_gate.Shape())
    added_rib = block([54, -2, 3], [63, 1, 5])
    pcb_to_cad = rigid_transform(((0, 1, 0), (-1, 0, 0), (0, 0, 1)), (40, 120, -7))
    write_step(out / 'housing-v1.step', parts, pcb_to_cad)
    write_step(out / 'housing-v2.step', [*parts, added_rib], pcb_to_cad)


if __name__ == '__main__':
    generate(ROOT / 'step-demo')
