"""Local-only desktop bootstrap for the isolated Portal DFM preview."""
from __future__ import annotations

import asyncio
import os
import pathlib
import socket
import webbrowser

data_home = pathlib.Path(os.environ.get("LOCALAPPDATA") or str(pathlib.Path.home()))
data_dir = data_home / "Portal-DFM-Revisao-Manual"
data_dir.mkdir(parents=True, exist_ok=True)
os.environ["PORTAL_DFM_DATA_DIR"] = str(data_dir)
from preview import app
from backend import database
import uvicorn
from starlette.responses import JSONResponse

# Remain compatible with base revisions that predate the preview directory option.
database.DATA_DIR = str(data_dir)
database.TREATED_EXPORT_DIR = str(data_dir / "tratados")
database.DB_PATH = str(data_dir / "dfm_scm.db")
database.PG_CONFIG_PATH = str(data_dir / "pg_config.json")

# Open the listening socket ourselves so the selected ephemeral port stays ours.
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.bind(("127.0.0.1", 0))
host = f"127.0.0.1:{sock.getsockname()[1]}"
url = f"http://{host}"

@app.middleware("http")
async def trusted_local_request_only(request, call_next):
    origin = request.headers.get("origin")
    fetch_site = request.headers.get("sec-fetch-site")
    if (
        request.headers.get("host") != host
        or (origin is not None and origin != url)
        or (fetch_site is not None and fetch_site not in {"same-origin", "none"})
    ):
        return JSONResponse({"detail": "Acesse pelo endereço local aberto pelo Portal DFM."}, status_code=403)
    return await call_next(request)

async def serve():
    config = uvicorn.Config(app, host="127.0.0.1", port=sock.getsockname()[1], log_level="warning", loop="asyncio", proxy_headers=False)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[sock]))
    while not server.started and not task.done():
        await asyncio.sleep(0.05)
    if server.started:
        print(f"Pronto. Abra o Portal DFM em {url}", flush=True)
        print("Use Ctrl+C ou feche esta janela para encerrar.", flush=True)
        if os.environ.get("PORTAL_DFM_NO_BROWSER") != "1":
            try:
                await asyncio.to_thread(webbrowser.open, url)
            except (OSError, webbrowser.Error):
                print("Não foi possível abrir o navegador automaticamente. Use o endereço acima.", flush=True)
    await task

try:
    asyncio.run(serve())
except KeyboardInterrupt:
    pass
