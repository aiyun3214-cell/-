from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import V2_DIR
from .db import init_db
from .routers import api, auth, campaign, cards, content, home, pages, pay, report, stock, trends


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="소성공인", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(pages.router)
app.include_router(report.router)
app.include_router(pay.router)
app.include_router(home.router)
app.include_router(auth.router)
app.include_router(campaign.router)
app.include_router(cards.router)
app.include_router(content.router)
app.include_router(stock.router)
app.include_router(api.router, prefix="/api")
app.include_router(trends.router, prefix="/api")
app.include_router(trends.page_router)
# 랜딩 v2의 화면(report.html, posts.html …)과 assets/ 를 /report.html, /assets/… 로 낸다. 다른 길이 없을 때만 걸리도록 맨 뒤에 둔다.
if V2_DIR.is_dir():
    app.mount("/", StaticFiles(directory=V2_DIR, html=True), name="v2")
