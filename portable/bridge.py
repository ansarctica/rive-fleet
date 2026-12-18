"""Entry point inside the isolated browser worker. No TCP sockets or host files."""

import json
import run
import time


# Same signed event check as the local server, delivered in memory in the browser.
def deliver(event, _port):
    body = json.dumps(event).encode()
    now = int(time.time())
    if not run.gateway.verify(body, f"t={now},v1={run.gateway.signature(body,now)}"):
        raise ValueError("Signature")
    return run.receive(event)


run.gateway.deliver = deliver
run.HOME.mkdir(exist_ok=True)
state_file = run.HOME / "state.json"


def dispatch(request):
    path, data, demo, raw = json.loads(request)
    state = raw or run.fresh()
    previous = state["rev"]
    if demo:
        run.DEMO = state
    else:
        state_file.write_text(json.dumps(state))
    try:
        if path == "/simulate":
            value = run.simulate(data)
        elif data is None:
            value = run.view(path)
        else:
            value = run.update(data, demo)
        after = run.load(demo)
        saved = after if after["rev"] != previous else None
        return json.dumps(dict(value=value, saved=saved))
    except Exception as exc:
        return json.dumps(
            dict(error=str(exc)[:180] or "Données invalides / Invalid data")
        )
    finally:
        # Durable state lives in IndexedDB. Drop transient server file snapshots.
        for f in run.HOME.glob("revision-*.json"):
            f.unlink()
