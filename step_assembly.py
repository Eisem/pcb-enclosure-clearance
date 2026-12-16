"""Load a flat STEP assembly by product names and preserve instance placements."""

from OCP.IFSelect import IFSelect_RetDone
from OCP.OCP.collections import Sequence_TDF_Label
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.XCAFDoc import XCAFDoc_DocumentTool

from step_geometry import aligned_solid, iter_solids


def read_assembly(path, transform):
    reader = STEPCAFControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise ValueError(f'Cannot read STEP assembly: {path}')
    reader.ChangeReader().SetSystemLengthUnit(1.0)
    document = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    if not reader.Transfer(document):
        raise ValueError(f'Cannot transfer STEP assembly: {path}')
    tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    roots = Sequence_TDF_Label()
    tool.GetFreeShapes(roots)
    labels = Sequence_TDF_Label()
    if roots.Length() != 1 or not tool.GetComponents_s(roots.Value(1), labels, False):
        raise ValueError(f'Expected one STEP assembly root: {path}')

    parts = {}
    for index in range(1, labels.Length() + 1):
        instance = labels.Value(index)
        product = TDF_Label()
        name = TDataStd_Name()
        if (not tool.GetReferredShape_s(instance, product) or tool.IsAssembly_s(product)
                or not product.FindAttribute(TDataStd_Name.GetID_s(), name)):
            raise ValueError(f'Expected a named, non-nested STEP part: {path} part {index}')
        key = name.Get().ToExtString()
        if key in parts:
            raise ValueError(f'Duplicate STEP part name: {key}')
        shape = tool.GetShape_s(instance)
        solids = list(iter_solids(shape))
        if len(solids) != 1 or TopExp_Explorer(shape, TopAbs_FACE, TopAbs_SOLID).More():
            raise ValueError(f'Expected one closed solid in STEP part: {key}')
        parts[key] = aligned_solid(solids[0], key, transform)
    if not parts:
        raise ValueError(f'STEP assembly has no solid parts: {path}')
    return parts
