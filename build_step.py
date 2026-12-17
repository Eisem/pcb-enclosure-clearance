"""Build the offline OCCT edition of the probe. No service or pairing key."""
import hashlib
import json
from zipfile import ZIP_DEFLATED, ZipFile

from build_probe import ROOT, SOURCE, build

OCCT = ROOT / 'artifacts/occt/node_modules/replicad-opencascadejs'
TARGET = ROOT / 'artifacts/plugin/clearance-step.eext'


def verified(suffix, digest):
    data = (OCCT / 'dist' / ('replicad_single.' + suffix)).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Expected replicad-opencascadejs@1.2.1')
    return data


def bindings():
    # The extension sandbox has no Function constructor. Replace both dynamic
    # Embind trampolines with static dispatch for this exact Emscripten build.
    src = verified('js', '465b68c209b416396857fad30a6e33e7f5407907373cfe240c194af6d80c4a1d').decode()
    src = src[:src.index('var aa=')] + (
        'var ca=false,ba=false,fa="clearance",ha=(a,b)=>{throw b},ja="",ka,la;'
    ) + src[src.index('var oa=console.log'):]
    src = src[:src.index('function Ec(')] + """
    function Ec(name,types,owner,invoke,fn) {
      const receiver = types[1] != null && owner != null
      const dynamic = Dc(types)
      const count = types.length-2
      const method = function(...args) {
        const stack = dynamic ? [] : null
        const wired = [fn]
        const first = receiver ? 1 : 2
        try {
          for(let i=first;i<types.length;i++)
            wired.push(types[i].kb(stack,i===1 ? this : args[i-2]))
          const value = invoke(...wired)
          if(!types[0].yc) return types[0].cb(value)
        } finally {
          if(dynamic) Mb(stack)
          else for(let i=1;i<wired.length;i++) {
            const type=types[first+i-1]
            if(type.lb) type.lb(wired[i])
          }
        }
      }
      Object.defineProperty(method,'length',{value:count})
      return ac(name,method)
    }
    """ + src[src.index('var Gc='):]
    src = src[:src.index('a--;var h={toValue:Z}')] + """
    const mode=c
    c=function(handle,methodName,destructorsRef,args) {
      const values=g.map((read,i)=>read(args+8*i))
      const obj=mode===3 ? null : Z(handle)
      let value
      if(mode===0) value=obj(...values)
      else if(mode===1) value=obj[jd(methodName)](...values)
      else if(mode===2) value=new obj(...values)
      else if(mode===3) value=values[values.length-1] // Embind cast expression
      else throw Error('Unsupported OCCT callback')
      if(!b.yc) return gd(e,destructorsRef,value)
    }
    return ed(c)},b:Mc""" + src.split('return ed(ac(b,c))},b:Mc', 1)[1]
    # Always instantiate the supplied package bytes. Propagate compilation errors.
    src = src[:src.index('var b={a:Cd},c=Module.instantiateWasm')] + (
        'return a((await WebAssembly.instantiate(Module.bytes,{a:Cd})).instance)}());'
    ) + src[src.index('await (async function(){xa();'):]
    src = src.replace('export default Module;', '')
    assert 'new Function' not in src and 'import.meta' not in src
    return src


def main():
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    base = TARGET.with_name('clearance-probe.eext')
    build(base)
    with ZipFile(base) as old, ZipFile(TARGET, 'w', ZIP_DEFLATED) as out:
        config = json.loads(old.read('extension.json'))
        config.update(version='0.4.0', description='只读 PCB 查询和内置 OCCT WASM 插拔路径检查')
        out.writestr('extension.json', json.dumps(config, ensure_ascii=False))
        for name in ['iframe/index.html', 'assets/add.wasm']:
            out.writestr(name, old.read(name))
        out.writestr('assets/occt.wasm', verified('wasm',
            'a9335919fa64bfeaee3e241d3139ad134022682429c6688e20d8ca12093d33d9'))
        out.write(OCCT / 'LICENSE', 'licenses/replicad-opencascadejs.txt')
        entry = old.read('dist/index.js').decode().replace("'0.3.0'", "'0.4.0'")
        entry = entry.replace("methods:['capabilities','inspect']", "methods:['capabilities','inspect','check']")
        entry = entry.replace('step:false', 'step:true')
        entry = entry.replace('  registered=true', '  registerStep(api)\n  registered=true')
        kernel = (SOURCE / 'step.js').read_text(encoding='utf8')
        out.writestr('dist/index.js', entry.replace('let registered=false',
                     bindings() + '\n' + kernel + '\nlet registered=false'))
    print(TARGET)


if __name__ == '__main__':
    main()
