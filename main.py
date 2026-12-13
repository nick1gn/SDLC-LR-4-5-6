
from fastapi import FastAPI, HTTPException

app = FastAPI()


def factorize(n: int):
    factors = []
    divisor = 2

    while divisor * divisor <= n:
        count = 0

        while n % divisor == 0:
            n //= divisor
            count += 1

        if count > 0:
            factors.append((divisor, count))

        divisor += 1

    if n > 1:
        factors.append((n, 1))

    return factors


@app.get("/factorize/{n}")
def get_factorization(n: int):
    if n < 1:
        raise HTTPException(
            status_code=400,
            detail="Число должно быть натуральным"
        )

    factors = factorize(n)

    if n == 1:
        result = "1 не является простым числом и не раскладывается на простые множители"
    elif len(factors) == 1 and factors[0][1] == 1:
        result = f"{n} — число является простым"
    else:
        parts = []

        for prime, power in factors:
            if power == 1:
                parts.append(str(prime))
            else:
                parts.append(f"{prime}^{power}")

        result = f"{n} = {' * '.join(parts)}"

    print(result)

    return {"number": n, "result": result}

# Laboratory 4 extension: pawnshop REST API; original factorization remains intact.
import os
import time
from collections import defaultdict, deque
from threading import Lock
from contextlib import asynccontextmanager
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pawn_api import router
from db import init_db

app.include_router(router)

@app.on_event('startup')
def start_pawn_db():
    init_db()

@app.exception_handler(HTTPException)
async def unified_http_error(request: Request, exc: HTTPException):
    if request.url.path.startswith('/factorize/'):
        return JSONResponse(status_code=exc.status_code,content={'detail':exc.detail})
    if isinstance(exc.detail,dict) and 'error' in exc.detail:
        return JSONResponse(status_code=exc.status_code,content=exc.detail)
    return JSONResponse(status_code=exc.status_code,content={'error':{'code':'VALIDATION_ERROR' if exc.status_code in (400,422) else 'HTTP_ERROR','message':str(exc.detail)}})

@app.exception_handler(RequestValidationError)
async def validation_error(request:Request,exc:RequestValidationError):
    return JSONResponse(status_code=400,content={'error':{'code':'VALIDATION_ERROR','message':'Неверные параметры запроса','details':[{'field':'.'.join(map(str,e['loc'])),'message':e['msg']} for e in exc.errors()]}})

# Explicit 403 and 429 middleware per laboratory 4. We only enforce role-specific
# access in route dependencies, because endpoint permissions differ by path.
_limit_lock=Lock()
_requests=defaultdict(deque)
@app.middleware('http')
async def request_limit_middleware(request:Request,call_next):
    if request.url.path.startswith('/api/v1'):
        key=request.client.host if request.client else 'unknown'
        capacity=int(os.getenv('RATE_LIMIT', '120'))
        window=int(os.getenv('RATE_WINDOW_SECONDS','60'))
        current=time.monotonic()
        with _limit_lock:
            q=_requests[key]
            while q and current-q[0]>=window:q.popleft()
            if len(q)>=capacity:
                return JSONResponse(status_code=429,headers={'Retry-After':str(window)},content={'error':{'code':'TOO_MANY_REQUESTS','message':'Превышен лимит запросов'}})
            q.append(current)
    return await call_next(request)

@app.middleware('http')
async def forbidden_middleware(request:Request,call_next):
    # Explicit, manually implemented role gate (403). Authentication failures
    # remain 401 and are handled by each route's authorization dependency.
    from db import SessionLocal, Account
    path=request.url.path
    method=request.method
    admin_only=(path.startswith('/api/v1/operators') or
                (method in ('POST','PATCH','DELETE') and
                 (path.startswith('/api/v1/categories') or path.startswith('/api/v1/pledge-items'))))
    staff_only=(method in ('POST','PATCH','DELETE') and
                (path.startswith('/api/v1/transactions') or path.startswith('/api/v1/users/')))
    if admin_only or staff_only:
        raw=request.headers.get('X-User-Id')
        if raw:
            with SessionLocal() as db:
                
                try:
                    from uuid import UUID
                    account=db.get(Account,str(UUID(raw)))
                except (ValueError,TypeError):
                    account=None
                if account and account.is_logged_in and not account.is_blocked:
                    allowed={'ADMIN'} if admin_only else {'OPERATOR','ADMIN'}
                    if account.role not in allowed:
                        return JSONResponse(status_code=403,headers={'X-Access-Denied':'true'},content={'error':{'code':'FORBIDDEN','message':'Недостаточно прав'}})
    response=await call_next(request)
    if response.status_code==403:response.headers['X-Access-Denied']='true'
    return response

# Swagger UI uses the checked-in, fully documented OpenAPI contract instead of
# the generic schema inferred from untyped dict bodies.
def documented_openapi():
    if app.openapi_schema is not None:
        return app.openapi_schema
    from pathlib import Path
    import yaml
    file=Path(__file__).with_name('openapi.yaml')
    if file.exists():
        app.openapi_schema=yaml.safe_load(file.read_text(encoding='utf-8'))
    else:
        from fastapi.openapi.utils import get_openapi
        app.openapi_schema=get_openapi(title=app.title,version=app.version,routes=app.routes)
    return app.openapi_schema

app.openapi=documented_openapi
