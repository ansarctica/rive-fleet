// Keep browser storage separate per file. A transactional revision check prevents
// two tabs from committing different changes to the same account at once.
const offlineRequest = (() => {
  const url = URL.createObjectURL(new Blob([workerSource], { type: "application/javascript" }));
  const worker = new Worker(url);
  const pending = new Map();
  let serial = 0;
  const db = new Promise((resolve, reject) => {
    const req = indexedDB.open("rive-v1", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("workspaces");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  async function access(key, old, saved) {
    const store = await db;
    return new Promise((resolve, reject) => {
      const tx = store.transaction("workspaces", saved ? "readwrite" : "readonly");
      const rows = tx.objectStore("workspaces");
      const request = rows.get(key);
      request.onsuccess = () => {
        if (!saved) return;
        if ((request.result?.rev ?? 0) !== old) return tx.abort();
        if (request.result) rows.put(request.result, key + "|previous");
        rows.put(saved, key);
      };
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error || Error("Actualiser / Refresh"));
      tx.onerror = () => reject(tx.error);
    });
  }
  worker.onmessage = ({ data }) => {
    const cb = pending.get(data.id);
    pending.delete(data.id);
    if (data.error) cb.reject(Error(data.error));
    else cb.resolve(data);
  };
  worker.onerror = (e) => {
    for (const cb of pending.values()) cb.reject(Error(e.message));
    pending.clear();
  };
  return async (path, data) => {
    const sandbox = path.endsWith("?demo") || path === "/simulate";
    const key = location.pathname + (sandbox ? "|test" : "|main");
    const current = await access(key);
    const revision = current?.rev ?? 0;
    if (path.startsWith("/rev")) return revision;
    if (data && JSON.stringify(data).length > 32000000) throw Error("Max 32 MB");
    const { value, saved } = await new Promise((resolve, reject) => {
      const id = ++serial;
      pending.set(id, { resolve, reject });
      worker.postMessage({
        id,
        request: [path, data ?? null, sandbox, current],
        assets: id === 1 ? bundle : null,
      });
    });
    if (saved) await access(key, revision, saved);
    return value;
  };
})();
