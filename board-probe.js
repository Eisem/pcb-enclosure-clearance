const { mode, projectName, pcbId, designator = 'J1', layout, fromMil, toMil } = __CLI__.args;

if (mode === 'create-project') {
    const projectId = await eda.dmt_Project.createProject(
        projectName, projectName, undefined, undefined,
        'Digital PCB coordinate readback fixture'
    );
    if (!projectId) throw new Error('Could not create the local test project');
    let stage = 'activate project';
    try {
        const deadline = Date.now() + 25000;
        let current;
        let openRequested = false;
        while (Date.now() < deadline) {
            current = await eda.dmt_Project.getCurrentProjectInfo();
            if (current?.uuid === projectId && await eda.dmt_Project.waitForReady(projectId, 1000)) break;
            current = undefined;
            if (!openRequested) openRequested = await eda.dmt_Project.openProject(projectId);
            await new Promise(resolve => setTimeout(resolve, 400));
        }
        if (!current) throw new Error(`Project never became active (open returned ${openRequested})`);

        const defaultBoard = current.data?.find(board => board.pcb?.uuid);
        if (defaultBoard) return { projectId, pcbId: defaultBoard.pcb.uuid, board: defaultBoard.name };

        stage = 'create schematic';
        const schematicId = await eda.dmt_Schematic.createSchematic();
        if (!schematicId || !(await eda.dmt_Project.waitForReady(projectId, 5000))) throw new Error('Schematic not ready');
        stage = 'create schematic page';
        if (!(await eda.dmt_Schematic.createSchematicPage(schematicId))) throw new Error('Could not create the page');
        stage = 'create PCB';
        const newPcbId = await eda.dmt_Pcb.createPcb();
        if (!newPcbId || !(await eda.dmt_Project.waitForReady(projectId, 5000))) throw new Error('PCB not ready');
        stage = 'link board documents';
        const board = await eda.dmt_Board.createBoard(schematicId, newPcbId);
        await eda.dmt_Project.waitForReady(projectId, 5000);
        return { projectId, pcbId: newPcbId, board };
    } catch (error) {
        throw new Error(`${stage}: ${error.message || error}`);
    }
}

const tabId = await eda.dmt_EditorControl.openDocument(pcbId);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('The target PCB document is not ready');
}

async function getDevice(supplierId) {
    const matches = await eda.lib_Device.searchByProperties({ supplierId }, undefined, undefined, undefined, 10, 1);
    if (!matches.length) throw new Error(`Device ${supplierId} could not be found in the device library`);
    return { libraryUuid: await eda.lib_LibrariesList.getSystemLibraryUuid(), uuid: matches[0].uuid };
}

async function placeDevice(device, part) {
    const component = await eda.pcb_PrimitiveComponent.create(device, part.layer, part.x, part.y, part.rotation, false);
    if (!component) throw new Error(`Could not place ${part.designator}`);
    const id = component.getState_PrimitiveId();
    const changed = await eda.pcb_PrimitiveComponent.modify(id, { designator: part.designator });
    if (!changed) throw new Error(`Could not assign ${part.designator}`);
    return id;
}

function snapshot(component) {
    return {
        pcbId,
        primitiveId: component.getState_PrimitiveId(),
        designator: component.getState_Designator(),
        supplierId: component.getState_SupplierId(),
        xMil: component.getState_X(),
        yMil: component.getState_Y(),
        rotationDeg: component.getState_Rotation(),
        layer: component.getState_Layer()
    };
}

if (mode === 'place' || mode === 'place-layout') {
    const existing = await eda.pcb_PrimitiveComponent.getAll();
    if (existing.length) throw new Error('Expected an empty test PCB');
    const outlineMil = layout?.outlineMil ?? [
        100, 100, 'L', 1700, 100, 1700, 1100, 100, 1100, 100, 100
    ];
    const polygon = eda.pcb_MathPolygon.createPolygon(outlineMil);
    const outline = await eda.pcb_PrimitivePolyline.create('', 11, polygon, 10, false);
    if (!outline) throw new Error('Could not create the test outline');

    const parts = layout?.parts ?? [{ supplierId: 'C158012', designator: 'J1', layer: 1, x: 500, y: 800, rotation: 0 }];
    const devices = new Map();
    const ids = [];
    for (const part of parts) {
        if (!devices.has(part.supplierId)) devices.set(part.supplierId, await getDevice(part.supplierId));
        ids.push(await placeDevice(devices.get(part.supplierId), part));
    }
    await eda.pcb_Document.save();
    return { pcbId, primitiveId: ids[0], componentCount: ids.length, outlineId: outline.getState_PrimitiveId() };
}

const components = await eda.pcb_PrimitiveComponent.getAll();
if (mode === 'capture-board') {
    return { pcbId, components: components.map(snapshot) };
}
const matches = components.filter(component => component.getState_Designator() === designator);
if (mode === 'capture' && matches.length === 0) {
    return { pcbId, designator, unavailable: 'connector-not-found' };
}
if (matches.length !== 1) throw new Error(`Expected exactly one ${designator} on the PCB; found ${matches.length}`);
const connector = matches[0];

if (mode === 'move' || mode === 'restore' || mode === 'move-demo-port') {
    const coordinates = { move: [500, 800, 900, 650], restore: [900, 650, 500, 800] };
    const [startX, startY, targetX, targetY] = coordinates[mode] ?? [...fromMil, ...toMil];
    const x = connector.getState_X();
    const y = connector.getState_Y();
    if (x !== startX || y !== startY) throw new Error(`Unexpected starting position (${x}, ${y})`);
    const changed = await eda.pcb_PrimitiveComponent.modify(connector.getState_PrimitiveId(), { x: targetX, y: targetY });
    if (!changed) throw new Error('Could not move J1');
    await eda.pcb_Document.save();
    return { pcbId, primitiveId: connector.getState_PrimitiveId() };
}

if (mode !== 'read' && mode !== 'capture') throw new Error(`Unsupported probe mode: ${mode}`);
return snapshot(connector);
