// Test-only adapter for an unpacked build. Remap resource access and isolate
// registration from any installed version; the packaged entry is unchanged.
const namespace='clearanceTest'+Date.now()
const registeredNames=[]
const host={
  dmt_SelectControl:eda.dmt_SelectControl,
  pcb_PrimitiveComponent:eda.pcb_PrimitiveComponent,
  pcb_SelectControl:eda.pcb_SelectControl,
  sys_FileSystem:{getExtensionFile(name) {
    if(name!=='assets/occt.wasm') throw Error('Unexpected asset')
    return eda.sys_FileSystem.readFileFromFileSystem(wasmPath)
  }},
  sys_ExternalApi:{register(ns,name,...rest) {
    eda.sys_ExternalApi.register(namespace,name,...rest)
    registeredNames.push(name)
  }}
}
try {
  ;(function(eda){
    /* PACKAGE_ENTRY */
  })(host)
  /* COMMAND */
} finally {
  for(const name of registeredNames) eda.sys_ExternalApi.unregister(namespace,name)
}
