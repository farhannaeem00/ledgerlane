from fastapi import APIRouter

from app.api.v1 import (
    agents,
    approvals,
    auth,
    customers,
    dashboard,
    health,
    invoice_import,
    invoices,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(customers.router)
api_router.include_router(invoice_import.router)
api_router.include_router(invoices.router)
api_router.include_router(agents.router)
api_router.include_router(dashboard.router)
api_router.include_router(approvals.router)