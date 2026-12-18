// The runtime receives its three resources from memory. No HTTP fallback.
async function start(assets) {
  const bytes = s => Uint8Array.from(atob(s), c=>c.charCodeAt(0))
  const sources = new Map()
  for (const [name, data] of Object.entries(assets)) {
    if (name==="project") continue
    const body = new Blob([bytes(data)]).stream().pipeThrough(new DecompressionStream("gzip"))
    const type = name.endsWith("wasm") ? "application/wasm" : name.endsWith("js") ? "application/javascript" : "application/octet-stream"
    sources.set(name, new Blob([await new Response(body).arrayBuffer()], {type}))
  }
  self.fetch = async url => {
    const name = String(url).split("/").at(-1)
    if (!sources.has(name)) throw Error("Missing asset · "+name)
    const blob=sources.get(name)
    return new Response(blob, {headers:{"Content-Type":blob.type}})
  }
  for (const name of ["pyodide.js","pyodide.asm.js"]) {
    const url = URL.createObjectURL(sources.get(name))
    importScripts(url)
    URL.revokeObjectURL(url)
  }
  const py=await loadPyodide({indexURL:"https://rive.invalid/"})
  sources.clear()
  py.unpackArchive(bytes(assets.project), "zip")
  py.runPython(/*PYTHON*/)
  return py.globals.get("dispatch")
}
let engine
self.onmessage = async ({data:{id, request, assets}}) => {
  try {
    if (assets) engine = start(assets)
    const call = await engine
    postMessage({id, ...JSON.parse(call(JSON.stringify(request)))})
  } catch(e) {
    console.error(e)
    postMessage({id,error:String(e)})
  }
}
