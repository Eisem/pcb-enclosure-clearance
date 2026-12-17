"""Generate a separate J2 path obstruction in step-demo's CAD frame."""
from generate_step_fixture import ROOT, block, rigid_transform, write_step


def generate(path):
    transform = rigid_transform(((0, 1, 0), (-1, 0, 0), (0, 0, 1)), (40, 120, -7))
    write_step(path, [block([80, 24, 3], [82, 32, 5])], transform)


if __name__ == '__main__':
    generate(ROOT / 'step-demo/j2-rib.step')
