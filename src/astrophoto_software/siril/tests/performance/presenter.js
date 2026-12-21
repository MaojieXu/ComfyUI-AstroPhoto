// Browser benchmark only. Both presenters draw at the native trial resolution.
window.createPresenter = requested => {
  const surface = () => {
    const el = document.createElement('canvas')
    el.style.cssText = 'max-width:96vw;max-height:92vh;display:block;margin:auto'
    return el
  }
  const gpu = surface(), cpu = surface()
  const gl = requested !== 'canvas' && gpu.getContext('webgl2', {
    preserveDrawingBuffer: true, antialias: false, alpha: false
  })
  const debug = gl && gl.getExtension('WEBGL_debug_renderer_info')
  const device = debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : 'unknown'
  if (!gl && requested === 'webgl') throw Error('WebGL2 unavailable')
  const ctx = cpu.getContext('2d', {alpha:false})
  let curve, texture
  if (gl) {
    const program = gl.createProgram()
    function attach(type, source) {
      const shader = gl.createShader(type)
      gl.shaderSource(shader, '#version 300 es\n' + source)
      gl.compileShader(shader)
      if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader))
      gl.attachShader(program,shader)
    }
    attach(gl.VERTEX_SHADER, `
      void main(){
        vec2 p = vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
        gl_Position = vec4(p*2.-1.,0.,1.);
      }`)
    attach(gl.FRAGMENT_SHADER, `
      precision highp float;
      uniform highp sampler2D imageData;
      uniform vec4 curve;
      out vec4 color;
      void main(){
        ivec2 p = ivec2(gl_FragCoord.xy);
        if(curve.w>0.) p.y = textureSize(imageData,0).y-1-p.y;
        float x = texelFetch(imageData,p,0).r;
        float t = clamp((x-curve.x)/(curve.y-curve.x),0.,1.);
        float y = (1.-curve.z)*t/(curve.z+(1.-2.*curve.z)*t);
        color = vec4(vec3(isnan(x)||isinf(x) ? 0. : y),1.);
      }`)
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
    gl.useProgram(program)
    gl.disable(gl.DITHER)
    curve = gl.getUniformLocation(program,'curve')
    texture = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D,texture)
    for (const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D,p,gl.NEAREST)
  }
  const hardware = gl && !/swiftshader|llvmpipe|software|basic render/i.test(device)
  const renderer = requested==='canvas' || (requested==='auto' && !hardware) ? 'canvas' : 'webgl'
  const gpuAllowed = renderer==='webgl'
  const limit = gl && gl.getParameter(gl.MAX_TEXTURE_SIZE)
  async function draw(response, route, w, h, times) {
    const gpuPath = route==='matrix' && gpuAllowed
    const el = gpuPath ? gpu : cpu
    if (el.width!==w || el.height!==h) { el.width=w; el.height=h }
    if (route==='png') {
      const blob = await response.blob()
      times.bytes = blob.size
      times.body = performance.now()
      const bitmap = await createImageBitmap(blob)
      times.ready = performance.now()
      if(bitmap.width!==w || bitmap.height!==h) throw Error('PNG resized')
      ctx.drawImage(bitmap,0,0)
      bitmap.close()
    } else {
      const packet = await response.arrayBuffer()
      times.body = performance.now()
      times.bytes = packet.byteLength
      if (packet.byteLength !== 16+4*w*h) throw Error('Invalid matrix size')
      const params = new Float32Array(packet,0,4)
      const data = new Float32Array(packet,16)
      if (gpuPath) {
        if (w>limit || h>limit || gl.drawingBufferWidth!==w || gl.drawingBufferHeight!==h)
          throw Error('WebGL size limit exceeded; rerun with canvas')
        gl.viewport(0,0,w,h)
        gl.uniform4fv(curve,params)
        gl.texImage2D(gl.TEXTURE_2D,0,gl.R32F,w,h,0,gl.RED,gl.FLOAT,data)
        times.ready = performance.now()
        gl.drawArrays(gl.TRIANGLES,0,3)
        gl.finish()
        if (gl.isContextLost() || gl.getError()!==gl.NO_ERROR) throw Error('WebGL draw failed')
      } else {
        const [black, white, mid, top] = params
        const frame = ctx.createImageData(w,h)
        times.ready = performance.now()
        const rgba = frame.data
        for(let y=0;y<h;y++) {
          let dst = (top ? y : h-1-y)*w*4
          for(let i=y*w;i<(y+1)*w;i++) {
            const x = Math.min(1,Math.max(0,(data[i]-black)/(white-black)))
            const value = Number.isFinite(data[i]) ? 255*(1-mid)*x/(mid+(1-2*mid)*x) : 0
            rgba[dst++]=value
            rgba[dst++]=value
            rgba[dst++]=value
            rgba[dst++]=255
          }
        }
        ctx.putImageData(frame,0,0)
      }
    }
    if (!el.isConnected) document.body.replaceChildren(el)
    times.draw = performance.now()
    await new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))
    times.paint = performance.now()
    if (!el.getBoundingClientRect().width || document.hidden) throw Error('Keep the benchmark visible')
    // Read back after timing. Sample 16 complete scanlines including both boundaries.
    const samples = []
    for(let row=0; row<16; row++) {
      const y = Math.round(row*(h-1)/15)
      const line = gpuPath ? new Uint8Array(w*4) : ctx.getImageData(0,y,w,1).data
      if (gpuPath) gl.readPixels(0,h-1-y,w,1,gl.RGBA,gl.UNSIGNED_BYTE,line)
      for(let j=0;j<line.length;j+=4) samples.push(line[j])
    }
    return samples
  }
  return {renderer,device,limit,draw}
}
