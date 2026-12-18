# Standalone runtime

The standalone file redistributes the unmodified JavaScript, WebAssembly, standard library and package metadata from [Pyodide 0.27.7](https://github.com/pyodide/pyodide/tree/0.27.7) as compressed assets. Its source is available at that tag under the [Mozilla Public License 2.0](notices/Pyodide-LICENSE.txt). The bundled interpreter uses [CPython 3.12.7](https://github.com/python/cpython/tree/v3.12.7) under the [Python license](notices/Python-LICENSE.txt). The worker serves the runtime from memory. The npm dependencies are only needed for rebuilding.

The interface uses [Inter](../app/static/Inter-LICENSE.txt) and [Lucide](../app/static/Lucide-LICENSE.txt). The print editions include the [Inter license](../docs/part-a/fonts/OFL.txt).
