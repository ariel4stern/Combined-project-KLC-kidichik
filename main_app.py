"""Full project: one server and one public link for KLC and Counting.

Run:  python main_app.py

/                KLC sign-in, followed by the two-button main screen
/klc/...         klc_project
/counting/...    counting_project

The databases, backups, reports and .env are in this folder.
Phone entry signs in through KLC and returns to the two-button screen; opening KLC keeps the existing
role routing (counter to counting, worker to the KLC mobile screen).
"""
import importlib.util
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)          # the counting DAL modules use a relative database path / reports folder

from dotenv import load_dotenv

load_dotenv(BASE_DIR / '.env')

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse


def load_project(folder: str, module_name: str):
    """Imports <folder>/main_app.py under its own module name."""
    sys.path.insert(0, str(BASE_DIR / folder))
    spec = importlib.util.spec_from_file_location(module_name, BASE_DIR / folder / 'main_app.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


# Both projects have packages called dal_pages and router_pages. Counting is loaded first and its
# packages are then removed from the import cache, so KLC gets its own ones. KLC is loaded last
# because it also imports dal_pages while it is running.
counting = load_project('counting_project', 'counting_app')
counting.REQUIRE_ADMIN_AUTH = False  # The combined app uses the KLC session as its only sign-in.
for name in [m for m in sys.modules if m.split('.')[0] in ('dal_pages', 'router_pages')]:
    del sys.modules[name]
klc = load_project('klc_project', 'klc_app')

from dal_pages.c_dal_sessions import get_session_user      # KLC
from router_pages.dependencies import COOKIE               # KLC


def init_databases():
    klc.initialize_database()
    counting.init_database()


@asynccontextmanager
async def lifespan(_app):
    init_databases()        # mounted apps don't run their own startup
    yield


app = FastAPI(title='Kidichic Logistics Center', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware('http')
async def counting_project_login(request: Request, call_next):
    """All Counting routes require KLC sign-in; mobile counting remains role-restricted."""
    path = request.url.path
    if path.startswith('/counting'):
        user = get_session_user(request.cookies.get(COOKIE))
        if not user:
            if path.startswith('/counting/api/'):
                return JSONResponse({'ok': False, 'message': 'נדרשת כניסה למערכת. התחבר דרך KLC.'},
                                    status_code=401)
            agent = request.headers.get('user-agent', '').lower()
            login_page = '/klc/mobile' if any(x in agent for x in ('mobi', 'android', 'iphone', 'ipad')) else '/klc/admin'
            return RedirectResponse(login_page + '?next=/')
        if path.startswith(('/counting/mobile', '/counting/api/mobile')) and user['role'] not in ('counter', 'admin'):
            if path.startswith('/counting/api/'):
                return JSONResponse({'ok': False, 'message': 'הגישה למסך הספירה מותרת לסופר או למנהל.'},
                                    status_code=403)
            return RedirectResponse('/klc/mobile')
    return await call_next(request)


@app.get('/', include_in_schema=False)
def main_screen(request: Request):
    if not get_session_user(request.cookies.get(COOKIE)):
        agent = request.headers.get('user-agent', '').lower()
        login_page = '/klc/mobile' if any(x in agent for x in ('mobi', 'android', 'iphone', 'ipad')) else '/klc/admin'
        return RedirectResponse(login_page + '?next=/')
    return FileResponse(BASE_DIR / 'main_screen.html')


@app.get('/mobile', include_in_schema=False)
def phone_entry():
    return RedirectResponse('/')


app.mount('/klc', klc.app)
app.mount('/counting', counting.app)


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    host = os.getenv('HOST', '127.0.0.1')
    port = int(os.getenv('PORT', '8000'))
    shown_host = 'localhost' if host in ('0.0.0.0', '::') else host

    init_databases()        # before the public tunnel, so the database and admin account exist
    public = klc.start_ngrok(port)

    links = [('Local ', f'http://{shown_host}:{port}')]
    if public:
        links.append(('Public', public[0]))
    print('=' * 70)
    for title, url in links:
        print(f'{title} main screen : {url}/')
        print(f'{title} phone       : {url}/mobile')
    print('=' * 70, flush=True)

    try:
        # Trust X-Forwarded-Proto from local ngrok agent only.
        uvicorn.run(app, host=host, port=port, proxy_headers=True, forwarded_allow_ips='127.0.0.1')
    finally:
        if public:
            try:
                from pyngrok import ngrok
                ngrok.disconnect(public[0], pyngrok_config=public[1])
                ngrok.kill(pyngrok_config=public[1])
            except Exception:
                pass


if __name__ == '__main__':
    main()
