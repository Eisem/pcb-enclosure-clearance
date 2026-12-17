// Orthographic CAD viewport. All vertices stay in the PCB's millimetre frame.
export function viewport(canvas) {
  const gl = canvas.getContext('webgl2', {antialias:true, alpha:true})
  if (!gl) throw Error('需要 WebGL 2，请启用浏览器图形加速。')
  const program = gl.createProgram()
  function shader(kind, source) {
    const s = gl.createShader(kind)
    gl.shaderSource(s, '#version 300 es\n' + source)
    gl.compileShader(s)
    if (!gl.getShaderParameter(s,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s))
    gl.attachShader(program,s)
  }
  shader(gl.VERTEX_SHADER, `
    layout(location=0) in vec3 pos;
    uniform vec3 center, rightAxis, upAxis, toward, scale;
    uniform vec2 pan;
    out vec3 v;
    void main(){
      vec3 d=pos-center;
      v=vec3(dot(d,rightAxis),dot(d,upAxis),-dot(d,toward));
      gl_Position=vec4(v*scale+vec3(pan,0.),1.);
      gl_PointSize=5.;
    }`)
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    in vec3 v;
    out vec4 color;
    uniform vec4 ink;
    uniform bool shade;
    void main(){
      vec3 n=normalize(cross(dFdx(v),dFdy(v)));
      float l=shade ? .46+.45*abs(n.z)+.18*n.y-.13*n.x : 1.;
      color=vec4(ink.rgb*l,ink.a);
    }`)
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  const loc = key => gl.getUniformLocation(program,key)
  gl.enable(gl.BLEND)
  gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
  gl.enable(gl.DEPTH_TEST)
  gl.depthFunc(gl.LEQUAL)
  let groups=[], center=[0,0,0], pan=[0,0], span=100, depth=1000, yaw=2.65, pitch=.55
  const visible = {shell:true,board:true,marker:true,path:true,hit:true}
  function add(layer, data, color, mode=gl.TRIANGLES) {
    if (!data.points.length) return
    const vao=gl.createVertexArray(), buffers=[]
    gl.bindVertexArray(vao)
    function bind(target, array) {
      const b=gl.createBuffer()
      buffers.push(b)
      gl.bindBuffer(target,b)
      gl.bufferData(target,array,gl.STATIC_DRAW)
    }
    bind(gl.ARRAY_BUFFER,new Float32Array(data.points))
    gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0)
    gl.enableVertexAttribArray(0)
    if(data.indices) bind(gl.ELEMENT_ARRAY_BUFFER,new Uint32Array(data.indices))
    groups.push({layer,data,color,mode,vao,buffers})
  }
  function discard(predicate) {
    groups=groups.filter(g=>{
      if(!predicate(g)) return true
      gl.deleteVertexArray(g.vao)
      g.buffers.forEach(b=>gl.deleteBuffer(b))
      return false
    })
  }
  function draw() {
    let w=canvas.clientWidth,h=canvas.clientHeight
    if(!w||!h) return
    const ratio=Math.min(devicePixelRatio,2)
    if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
      canvas.width=Math.round(w*ratio)
      canvas.height=Math.round(h*ratio)
    }
    gl.viewport(0,0,canvas.width,canvas.height)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    const [a,b,c,d]=[Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch)]
    const k=2*Math.min(w,h)/span
    gl.uniform3fv(loc('center'),center)
    gl.uniform3f(loc('rightAxis'),a,b,0)
    gl.uniform3f(loc('upAxis'),-b*d,a*d,c)
    gl.uniform3f(loc('toward'),b*c,-a*c,d)
    gl.uniform3f(loc('scale'),k/w,k/h,1/depth)
    gl.uniform2fv(loc('pan'),pan)
    // Independent depth layers keep internal collisions visible through the cover.
    for(const layer of ['shell','board','marker','path','hit']){
      if(!visible[layer]) continue
      gl.clear(gl.DEPTH_BUFFER_BIT)
      for(const g of groups){
        if(g.layer!==layer) continue
        gl.bindVertexArray(g.vao)
        gl.uniform4fv(loc('ink'),g.color)
        gl.uniform1i(loc('shade'),g.mode===gl.TRIANGLES)
        if(g.data.indices) gl.drawElements(g.mode,g.data.indices.length,gl.UNSIGNED_INT,0)
        else gl.drawArrays(g.mode,0,g.data.points.length/3)
      }
    }
    const step=10**Math.floor(Math.log10(180/k))
    const bar=document.querySelector('#scale')
    bar.style.width=step*k/2+'px'
    bar.textContent=Number(step.toPrecision(2))+' mm'
    const axes=document.querySelector('#axes').getContext('2d')
    axes.clearRect(0,0,100,100)
    ;[[a,b*d],[b,-a*d],[0,-c]].forEach(([x,y],i)=>{
      axes.strokeStyle=axes.fillStyle=['#ff897e','#55dac0','#7fb4ff'][i]
      axes.lineWidth=2
      axes.beginPath()
      axes.moveTo(50,50)
      axes.lineTo(50+x*28,50+y*28)
      axes.stroke()
      axes.font='bold 12px monospace'
      axes.fillText('XYZ'[i],46+x*38,54+y*38)
    })
  }
  function fit(layer) {
    const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
    for(const g of groups){
      if(layer && layer!==g.layer) continue
      g.data.points.forEach((v,i)=>{
        const j=i%3
        lo[j]=Math.min(lo[j],v)
        hi[j]=Math.max(hi[j],v)
      })
    }
    if(!isFinite(lo[0])) return
    center=lo.map((v,i)=>(v+hi[i])/2)
    span=layer==='marker'?30:Math.max(.1,Math.hypot(...hi.map((v,i)=>v-lo[i]))*1.22)
    if(!layer) depth=span*2
    pan=[0,0]
    draw()
  }
  function load(project){
    discard(()=>true)
    if(!project.shell.length && !project.components.length) return draw()
    for(const part of project.shell) add('shell',part,[.55,.69,.84,.82])
    const points=project.components.flatMap(p=>[p.x,p.y,0])
    add('board',{points},[.17,.92,.72,.82],gl.POINTS)
    const lines=[]
    for(const {start,mid,end} of project.outline){
      if(!start||!end) continue
      if(mid) lines.push(...start,0,...mid,0,...mid,0,...end,0)
      else lines.push(...start,0,...end,0)
    }
    add('board',{points:lines},[.28,1,.75,1],gl.LINES)
    yaw=2.65
    pitch=.55
    fit()
  }
  function mark({x,y}){
    discard(g=>g.layer==='marker')
    const points=[x-2,y,0,x+2,y,0,x,y-2,0,x,y+2,0]
    add('marker',{points},[1,1,1,1],gl.LINES)
    add('marker',{points:[x,y,0]},[1,1,1,1],gl.POINTS)
    fit()
  }
  function box([lo,hi],color){
    const points=[]
    for(let i=0;i<8;i++) for(let j=0;j<3;j++) points.push((i&(1<<j)?hi:lo)[j])
    const indices=[0,1,3,0,3,2,4,5,7,4,7,6,0,4,5,0,5,1,2,6,7,2,7,3,0,2,6,0,6,4,1,3,7,1,7,5]
    add('path',{points,indices},color)
    add('path',{points,indices:[0,1,1,3,3,2,2,0,4,5,5,7,7,6,6,4,0,4,1,5,2,6,3,7]},
        [1,.78,.25,1],gl.LINES)
  }
  function show(result){
    discard(g=>['hit','path'].includes(g.layer))
    if(!result) return draw()
    box(result.boxes.sweep,[1,.69,.13,.21])
    box(result.boxes.seated,[1,.74,.23,.85])
    result.hits.forEach(h=>add('hit',h,[1,.15,.19,1]))
    const dir=result.check.direction
    yaw=({'+Y':2.65,'-Y':-.5,'+X':1.1,'-X':-2.04})[dir]??-.65
    pitch=dir==='-Z'?-.6:.47
    fit('path')
  }
  canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId)
  canvas.oncontextmenu=e=>e.preventDefault()
  canvas.onpointermove=e=>{
    if(!canvas.hasPointerCapture(e.pointerId)) return
    if(e.shiftKey||e.buttons===2){
      pan[0]+=2*e.movementX/canvas.clientWidth
      pan[1]-=2*e.movementY/canvas.clientHeight
    }else{
      yaw-=e.movementX*.009
      pitch=Math.max(-1.57,Math.min(1.57,pitch+e.movementY*.009))
    }
    draw()
  }
  canvas.onwheel=e=>{
    e.preventDefault()
    span=Math.min(1e5,Math.max(.01,span*Math.exp(e.deltaY*.001)))
    draw()
  }
  new ResizeObserver(draw).observe(canvas)
  return {load,mark,show,fit,toggle(layer,state){visible[layer]=state;draw()}}
}
