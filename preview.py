"""Entry point for the local desktop edition."""
import os
from pathlib import Path
from urllib.parse import urlsplit

os.environ['PG_ENABLED'] = 'false'
from backend import database

root = os.environ.get('PORTAL_DFM_DATA_DIR')
if root:
    database.DATA_DIR = str(Path(root).resolve())
    database.DB_PATH = str(Path(root) / 'dfm_scm.db')
    database.TREATED_EXPORT_DIR = str(Path(root) / 'tratados')
    database.PG_CONFIG_PATH = str(Path(root) / 'pg_config.json')
database.psycopg2 = None
database.get_pg_config = lambda: {
    "enabled": False, "host": "localhost", "port": 5432,
    "database": "DFM_70", "user": "postgres", "schema": "dfm", "password": "",
}
from backend import main
main.seed_initial_data_if_needed = lambda: None
app = main.app
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
app.user_middleware = [m for m in app.user_middleware if m.cls is not CORSMiddleware]

@app.middleware('http')
async def isolate_preview(request, call_next):
    try:
        host = urlsplit('http://' + request.headers.get('host', '')).hostname
    except ValueError:
        host = None
    if host not in {'localhost', '127.0.0.1', '::1'}:
        return JSONResponse({'detail': 'Acesso somente neste computador.'}, status_code=403)
    if request.url.path.startswith('/api/db-config'):
        return JSONResponse({'detail': 'Configuração legada desabilitada nesta edição.'}, status_code=403)
    if request.method not in {'GET', 'HEAD'}:
        origin = request.headers.get('origin')
        if request.headers.get('sec-fetch-site') == 'cross-site' or (origin and origin != str(request.base_url).rstrip('/')):
            return JSONResponse({'detail': 'Origem não permitida.'}, status_code=403)
    return await call_next(request)

from fastapi.exceptions import RequestValidationError

@app.exception_handler(RequestValidationError)
async def safe_validation_error(request, exc):
    # Never echo fields (including a submitted password) to the browser.
    return JSONResponse({'detail': 'Confira os campos e o formato informado.'}, status_code=422,
                        headers={'Cache-Control': 'no-store'})
