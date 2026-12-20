"""Run with: uvicorn buddy.ui_app:app --host 127.0.0.1 --port 8741."""
from .main import app
from .nodes_ui import router
from .buddyview import router as buddyview_router
from .publishing import router as publishing_router
from trading.buddy_trader.api import api_router as trading_api_router
from trading.buddy_trader.api import dashboard_router as trading_dashboard_router

app.include_router(router)
app.include_router(buddyview_router)
app.include_router(publishing_router)
app.include_router(trading_api_router)
app.include_router(trading_dashboard_router)
