from fastapi import APIRouter
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from .models import Asset, AssetHistory, AssetStatus, RequestCategory, RequestStatus, Role, ServiceRequest
from .queries import asset_scope, check_access, get, paginate, request_scope, search_term
from .schemas import AssetDetail, AssetIn, AssetOut, Page, RequestIn, RequestOut, RequestUpdate
from .security import Admin, Current, DB
from .services import create_request, save_asset, update_request
from .tickets import PageNumber, PageSize, Search

router = APIRouter()


@router.get("/service-requests", response_model=Page[RequestOut], tags=["service requests"])
def list_requests(db: DB, user: Current, page: PageNumber = 1, size: PageSize = 15, q: Search = "",
                  status: RequestStatus | None = None, category: RequestCategory | None = None):
    statement = select(ServiceRequest).where(request_scope(user)).options(
        joinedload(ServiceRequest.requester), joinedload(ServiceRequest.team)
    ).order_by(ServiceRequest.created_at.desc(), ServiceRequest.id.desc())
    if q.strip():
        term = search_term(q.strip())
        statement = statement.where(or_(ServiceRequest.title.ilike(term), ServiceRequest.description.ilike(term)))
    if status:
        statement = statement.where(ServiceRequest.status == status)
    if category:
        statement = statement.where(ServiceRequest.category == category)
    return paginate(db, statement, page, size)


@router.post("/service-requests", response_model=RequestOut, status_code=201, tags=["service requests"])
def post_request(data: RequestIn, db: DB, user: Current):
    return create_request(db, user, data)


@router.get("/service-requests/{request_id}", response_model=RequestOut, tags=["service requests"])
def read_request(request_id: int, db: DB, user: Current):
    record = get(db, ServiceRequest, request_id)
    check_access(db, ServiceRequest, record, request_scope(user))
    return record


@router.patch("/service-requests/{request_id}", response_model=RequestOut, tags=["service requests"])
def patch_request(request_id: int, data: RequestUpdate, db: DB, user: Current):
    return update_request(db, user, request_id, data)


@router.get("/assets", response_model=Page[AssetOut], tags=["assets"])
def list_assets(db: DB, user: Current, page: PageNumber = 1, size: PageSize = 15, q: Search = "",
                status: AssetStatus | None = None):
    statement = select(Asset).where(asset_scope(user)).order_by(Asset.created_at.desc(), Asset.id.desc())
    if q.strip():
        term = search_term(q.strip())
        statement = statement.where(or_(Asset.name.ilike(term), Asset.serial_number.ilike(term),
                                        Asset.asset_type.ilike(term)))
    if status:
        statement = statement.where(Asset.status == status)
    return paginate(db, statement, page, size)


@router.post("/assets", response_model=AssetOut, status_code=201, tags=["assets"])
def post_asset(data: AssetIn, db: DB, user: Admin):
    return save_asset(db, user, data)


@router.get("/assets/{asset_id}", response_model=AssetDetail, tags=["assets"])
def read_asset(asset_id: int, db: DB, user: Current):
    asset = get(db, Asset, asset_id)
    check_access(db, Asset, asset, asset_scope(user))
    history = select(AssetHistory).where(AssetHistory.asset_id == asset_id).order_by(AssetHistory.id.desc())
    return {**AssetOut.model_validate(asset).model_dump(),
            "history": db.scalars(history).all() if user.role == Role.ADMIN else []}


@router.put("/assets/{asset_id}", response_model=AssetOut, tags=["assets"])
def put_asset(asset_id: int, data: AssetIn, db: DB, user: Admin):
    return save_asset(db, user, data, asset_id)
