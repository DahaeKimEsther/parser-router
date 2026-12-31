"""FastAPI 앱. 요청 15개(명세)를 엔진 입구(`SearchEngine`)와 저장소(`JobStore`) 위에 얇게 얹는다.

요청 처리 코드는 작업 상태를 `JobStore` 메서드로만 다루고, 작업 시작은 `submitter.submit`으로만 한다.
API 키는 서버 설정(환경 변수, .env)에서 `Secrets`로 옮겨 작업 실행 함수에만 넘긴다. 저장소·로그·응답에 쓰지 않는다.
접속 코드마다 계정이 하나이고, 자기 문서와 작업만 보인다. 유료 비용(`real` 엔진)은 계정 한도 안에서만 쓴다.
"""

import shutil
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from parser_router.errors import RouterError
from parser_router.parsers import PARSERS, get_parser
from parser_router.sampling import SamplePage
from parser_router.server import pages_view
from parser_router.server import store as states
from parser_router.server.config import (
    ANTHROPIC_KEY_NAME,
    JEV_KEY_NAME,
    MAX_ITERATIONS,
    MAX_SAMPLE_PAGES,
    MAX_UPLOAD_BYTES,
    MIN_SAMPLE_PAGES,
    Settings,
)
from parser_router.server.db import Database, User
from parser_router.server.engine import (
    PageRef,
    RealEngine,
    SearchEngine,
    SearchSpec,
    Secrets,
)
from parser_router.server.errors import (
    ApiError,
    bad_request,
    conflict,
    install_error_handlers,
    not_found,
    too_large,
)
from parser_router.server.logs import job_context, logger, upload_tag
from parser_router.server.runner import ThreadSubmitter, run_job
from parser_router.server.store import JobNotFound, JobStore
from parser_router.server.uploads import StoredFile, UploadStore

ESTIMATE_NOTE = (
    "파서 비용은 목록 가격으로 계산한 값이고, Jev는 대략값입니다. "
    "반복마다 새 질문을 Jev에 다시 묻는 비용과 질문 만들기 비용은 들어 있지 않습니다."
)
OWNER_NAME = "default"  # 환경 변수의 접속 코드가 쓰는 계정


class Submitter(Protocol):
    def submit(self, fn) -> None: ...


@dataclass
class Services:
    settings: Settings
    db: Database
    store: JobStore
    uploads: UploadStore
    engine: SearchEngine
    submitter: Submitter
    # 업로드 삭제와 작업 생성이 겹치지 않게 하는 서비스 전체 잠금(짧은 구간만 잡는다)
    upload_lock: threading.Lock = field(default_factory=threading.Lock)


class PageIn(BaseModel):
    file: str
    page: int = Field(ge=1)


class EstimateIn(BaseModel):
    upload_id: str
    pages: list[PageIn]
    cheap: str
    expensive: str


class JobIn(EstimateIn):
    tolerance: float = Field(ge=0, le=1)
    max_iterations: int = Field(default=MAX_ITERATIONS, ge=1, le=MAX_ITERATIONS)
    max_jev_usd: float | None = Field(default=None, ge=0)
    accepted_estimate_usd: float = Field(ge=0)


class ResumeIn(BaseModel):
    accepted_estimate_usd: float = Field(ge=0)


def _check_pages(body: EstimateIn, files: list[StoredFile]) -> tuple[PageRef, ...]:
    for name in (body.cheap, body.expensive):
        try:
            get_parser(name)
        except RouterError as error:
            raise bad_request(str(error)) from None
    if body.cheap == body.expensive:
        raise bad_request("저렴한 파서와 비싼 파서가 같습니다.")
    if len(body.pages) > MAX_SAMPLE_PAGES:
        raise too_large(f"샘플은 최대 {MAX_SAMPLE_PAGES}쪽까지 고를 수 있습니다.")
    if len(body.pages) < MIN_SAMPLE_PAGES:
        raise bad_request(f"샘플은 최소 {MIN_SAMPLE_PAGES}쪽이 필요합니다.")
    counts = {file.name: file.pages for file in files}
    refs = tuple(PageRef(item.file, item.page) for item in body.pages)
    if len(set(refs)) != len(refs):
        raise bad_request("같은 쪽이 두 번 들어 있습니다.")
    for ref in refs:
        if ref.file not in counts:
            raise bad_request("올리지 않은 파일이 들어 있습니다.")
        if ref.page > counts[ref.file]:
            raise bad_request(f"{ref.page}쪽이 없는 파일이 있습니다.")
    return refs


def _estimate_dict(services: Services, files: list[StoredFile], refs: tuple[PageRef, ...], cheap: str, expensive: str) -> dict:
    paths = {file.name: file.path for file in files}
    estimate = services.engine.estimate([SamplePage(paths[ref.file], ref.page) for ref in refs], cheap, expensive)
    return {
        "pages": estimate.pages,
        "cheap_usd": round(estimate.cheap_usd, 6),
        "expensive_usd": round(estimate.expensive_usd, 6),
        "jev_usd_approx": round(estimate.jev_usd_approx, 6),
        "total_usd_approx": round(estimate.parsers_usd + estimate.jev_usd_approx, 6),
        "note": ESTIMATE_NOTE,
    }


def _check_accepted(estimate: dict, accepted: float) -> None:
    if estimate["total_usd_approx"] > accepted + 1e-9:
        raise ApiError(422, "estimate_changed", f"추정 비용이 확인한 금액보다 커졌습니다(지금 ${estimate['total_usd_approx']}). 다시 확인해 주세요.")


def _check_budget(services: Services, user_id: int, needed: float) -> None:
    if services.engine.kind != "real":
        return
    user = services.db.user(user_id)
    available = user.limit_usd - user.spent_usd - services.store.reserved_usd(user_id)
    if needed > available + 1e-9:
        raise ApiError(422, "limit_exceeded", f"남은 한도가 부족합니다(남음 ${max(available, 0):.4f}, 필요 ${needed:.4f}).")


def create_app(settings: Settings, engine: SearchEngine | None = None, submitter: Submitter | None = None) -> FastAPI:
    engine = engine or RealEngine()  # 기본은 항상 진짜. 모의 실행기는 mock_server.py가 직접 넘긴다
    logger.info("엔진: %s", type(engine).__name__)
    db = Database(settings.data_dir)
    db.ensure_user(OWNER_NAME, settings.access_code)
    services = Services(settings, db, JobStore(settings.data_dir, db), UploadStore(settings.data_dir), engine, submitter or ThreadSubmitter())
    for job_id in services.store.recover():
        if engine.kind == "real":
            services.store.charge(job_id)  # 꺼지기 직전에 쓴 비용

    def require_user(x_access_code: Annotated[str | None, Header()] = None) -> User:
        user = services.db.user_by_code(x_access_code) if x_access_code else None
        if user is None:
            raise ApiError(401, "unauthorized", "접속 코드가 없거나 틀렸습니다.")
        return user

    CurrentUser = Annotated[User, Depends(require_user)]

    def view_of(user: User, job_id: str, after: int = 0) -> states.JobView:
        try:
            view = services.store.view(job_id, after)
        except JobNotFound:
            raise not_found("작업") from None
        if view.user_id != user.id:  # 남의 작업은 있는지도 알려 주지 않는다
            raise not_found("작업")
        return view

    def files_of(user: User, upload_id: str) -> list[StoredFile]:
        if not services.db.owns_upload(upload_id, user.id):
            raise not_found("업로드")
        return services.uploads.files(upload_id)

    def secrets_for(cheap: str, expensive: str, max_iterations: int) -> Secrets:
        keys = settings.keys
        needed = [get_parser(cheap).key_name, get_parser(expensive).key_name, JEV_KEY_NAME]
        if max_iterations > 1:  # 질문 만들기(Anthropic)는 두 번째 반복부터다. 없으면 파서 비용을 쓰고 나서 멈춘다
            needed.append(ANTHROPIC_KEY_NAME)
        missing = sorted({name for name in needed if not keys.get(name)})
        if missing and services.engine.kind == "real":
            logger.error("서버에 키가 없습니다: %s", ", ".join(missing))  # 이름만
            raise ApiError(503, "server_keys_missing", "서버에 파서 키가 준비되지 않았습니다. 관리자에게 알려 주세요.")
        parsers = {get_parser(name).key_name: keys.get(get_parser(name).key_name, "") for name in (cheap, expensive)}
        return Secrets(parsers, keys.get(JEV_KEY_NAME, ""), keys.get(ANTHROPIC_KEY_NAME, ""))

    def start(job_id: str, secrets: Secrets) -> None:
        services.submitter.submit(lambda: run_job(job_id, services.store, services.engine, services.uploads, services.db, secrets, settings.data_dir))

    router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

    @router.get("/parsers")
    def parsers():
        return {
            "parsers": [{"name": p.name, "key_name": p.key_name, "cost_per_page": p.cost_per_page} for p in PARSERS.values()],
            "engine": services.engine.kind,
        }

    @router.post("/uploads")
    def upload(files: list[UploadFile], user: CurrentUser):
        stored: list[tuple[str, bytes]] = []
        for file in files:
            data = file.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                raise too_large(f"파일은 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB까지 올릴 수 있습니다.")
            name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
            if not name:
                raise bad_request("파일 이름이 없습니다.")
            stored.append((name, data))
        upload_id, saved = services.uploads.save(stored)
        services.db.add_upload(upload_id, user.id)
        logger.info("업로드 저장: %s 파일 %d개", upload_tag(upload_id), len(saved))
        return {"upload_id": upload_id, "files": [{"name": file.name, "pages": file.pages} for file in saved]}

    @router.delete("/uploads/{upload_id}", status_code=204)
    def delete_upload(upload_id: str, user: CurrentUser):
        with services.upload_lock:
            files_of(user, upload_id)
            if services.store.uses_upload(upload_id):  # 끝난 작업도 이 PDF를 쓴다(쪽 그림, 이어하기)
                raise conflict("이 업로드를 쓰는 작업이 있습니다. 그 작업을 먼저 지우세요.")
            services.uploads.delete(upload_id)
            services.db.delete_upload(upload_id)
        return Response(status_code=204)

    @router.post("/estimate")
    def estimate(body: EstimateIn, user: CurrentUser):
        files = files_of(user, body.upload_id)
        refs = _check_pages(body, files)
        return _estimate_dict(services, files, refs, body.cheap, body.expensive)

    @router.post("/jobs", status_code=202)
    def create_job(body: JobIn, user: CurrentUser):
        files = files_of(user, body.upload_id)
        refs = _check_pages(body, files)
        secrets = secrets_for(body.cheap, body.expensive, body.max_iterations)
        estimate = _estimate_dict(services, files, refs, body.cheap, body.expensive)
        _check_accepted(estimate, body.accepted_estimate_usd)
        spec = SearchSpec(refs, body.cheap, body.expensive, body.tolerance, body.max_iterations, body.max_jev_usd)
        with services.upload_lock:  # 한도 검사와 등록 사이에 다른 작업이 끼어들지 않게 한다
            files_of(user, body.upload_id)  # 검사하는 사이 지워졌을 수 있어 다시 확인하고 바로 등록한다
            _check_budget(services, user.id, estimate["total_usd_approx"])
            job_id = services.store.create(user.id, body.upload_id, spec, estimate["total_usd_approx"])
        with job_context(job_id):
            logger.info("작업 접수: %s 쪽 %d개, %s → %s", upload_tag(body.upload_id), len(refs), body.cheap, body.expensive)
            start(job_id, secrets)
        return {"job_id": job_id, "status": states.QUEUED}

    @router.get("/me")
    def me(user: CurrentUser):
        return {
            "name": user.name, "limit_usd": user.limit_usd, "spent_usd": round(user.spent_usd, 6),
            "remaining_usd": round(max(user.limit_usd - user.spent_usd, 0), 6),
        }

    @router.get("/jobs")
    def jobs(user: CurrentUser):
        listed = []
        for view in services.store.list_for_user(user.id):
            try:
                names = [file.name for file in services.uploads.files(view.upload_id)]
            except ApiError:  # 올린 문서만 지운 작업
                names = []
            used = [name for name in names if any(ref.file == name for ref in view.spec.pages)]
            listed.append({
                "job_id": view.job_id, "upload_id": view.upload_id, "status": view.status, "files": used, "pages": len(view.spec.pages),
                "cheap": view.spec.cheap, "expensive": view.spec.expensive, "created_at": view.created_at,
                "progress": {"page": view.progress.get("page", 0), "iteration": view.progress.get("iteration", 0)},
            })
        return {"jobs": listed}

    @router.get("/jobs/{job_id}")
    def job_status(job_id: str, user: CurrentUser, after: Annotated[int, Query(ge=0)] = 0):
        view = view_of(user, job_id, after)
        progress = {"page": 0, "pages": len(view.spec.pages), "iteration": 0, "max_iterations": view.spec.max_iterations, "spent_usd": 0.0, **view.progress}
        spec = view.spec
        body = {
            "job_id": view.job_id, "status": view.status,
            # 화면이 이어하기·지우기를 부르는 데 필요한 값. 키와 파일 이름은 넣지 않는다.
            "upload_id": view.upload_id, "cheap": spec.cheap, "expensive": spec.expensive,
            "tolerance": spec.tolerance, "max_iterations": spec.max_iterations,
            "progress": progress, "events": view.events, "next_after": view.next_after,
        }
        if view.error:
            body["error"] = view.error
        return body

    @router.post("/jobs/{job_id}/stop")
    def stop(job_id: str, user: CurrentUser):
        view_of(user, job_id)
        if not services.store.request_stop(job_id):
            raise conflict("이미 끝났거나 멈춘 작업입니다.")
        with job_context(job_id):
            logger.info("중단 요청")
        return {"status": states.STOPPING}

    @router.post("/jobs/{job_id}/resume", status_code=202)
    def resume(job_id: str, body: ResumeIn, user: CurrentUser):
        view = view_of(user, job_id)
        if view.status not in (states.STOPPED, states.FAILED):
            raise conflict("멈추거나 실패한 작업만 이어할 수 있습니다.")
        try:
            files = services.uploads.files(view.upload_id)
        except ApiError:
            raise conflict("올린 파일이 지워져 이어할 수 없습니다.") from None
        spec = view.spec
        secrets = secrets_for(spec.cheap, spec.expensive, spec.max_iterations)
        estimate = _estimate_dict(services, files, spec.pages, spec.cheap, spec.expensive)
        _check_accepted(estimate, body.accepted_estimate_usd)
        one_page = estimate["total_usd_approx"] / estimate["pages"]  # 저장된 쪽은 다시 안 내므로 시작에는 한 쪽 값만 본다
        with services.upload_lock:
            try:
                services.uploads.files(view.upload_id)  # 검사하는 사이 지워졌을 수 있어 다시 확인하고 바로 전환한다
            except ApiError:
                raise conflict("올린 파일이 지워져 이어할 수 없습니다.") from None
            _check_budget(services, user.id, one_page)
            try:
                resumed = services.store.transition(job_id, (states.STOPPED, states.FAILED), states.QUEUED)
                if resumed:  # 전환에 진 중복 요청(409)이 도는 작업의 예약액을 덮어쓰지 않게 한다
                    services.store.reserve(job_id, one_page)
            except JobNotFound:  # 그 사이 작업이 지워졌다
                raise not_found("작업") from None
        if not resumed:
            raise conflict("멈추거나 실패한 작업만 이어할 수 있습니다.")
        with job_context(job_id):
            logger.info("이어하기 접수")
            start(job_id, secrets)
        return {"job_id": job_id, "status": states.QUEUED}

    @router.get("/jobs/{job_id}/result")
    def result(job_id: str, user: CurrentUser):
        view = view_of(user, job_id)
        if view.status != states.FINISHED or view.result is None:
            raise conflict("끝난 작업만 결과를 볼 수 있습니다.")
        return view.result

    @router.get("/jobs/{job_id}/pages")
    def pages(job_id: str, user: CurrentUser):
        view = view_of(user, job_id)
        return {"pages": pages_view.list_pages(view, services.uploads.files(view.upload_id))}

    @router.get("/jobs/{job_id}/pages/{page_id}")
    def page(job_id: str, page_id: str, user: CurrentUser):
        view = view_of(user, job_id)
        detail = pages_view.page_detail(view, services.uploads.files(view.upload_id), page_id)
        if detail is None:
            raise not_found("쪽")
        return {**detail, "image_url": f"/api/jobs/{job_id}/pages/{page_id}/image"}

    @router.get("/jobs/{job_id}/pages/{page_id}/image")
    def page_image(job_id: str, page_id: str, user: CurrentUser):
        path = pages_view.image_path(view_of(user, job_id), page_id)
        if path is None:
            raise not_found("쪽 이미지")
        return FileResponse(path, media_type="image/png" if path.suffix == ".png" else "image/jpeg")

    @router.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: str, user: CurrentUser):
        view = view_of(user, job_id)
        try:
            deleted = services.store.delete_if_not_active(job_id)
        except JobNotFound:  # 그 사이 다른 요청이 지웠다
            raise not_found("작업") from None
        if not deleted:
            raise conflict("도는 중인 작업은 지울 수 없습니다. 먼저 중단하세요.")
        shutil.rmtree(view.store_dir, ignore_errors=True)  # 작업이 등록부에서 빠진 뒤라 이어하기가 이 폴더를 쓸 수 없다
        with job_context(job_id):
            logger.info("작업 삭제")
        return Response(status_code=204)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        # 서버를 끄면 도는 작업에 중단 표시를 켜고 대기 중인 작업은 버린다.
        for job_id in services.store.all_ids():
            services.store.request_stop(job_id)
        if hasattr(services.submitter, "shutdown"):
            services.submitter.shutdown()

    app = FastAPI(title="parser-router server", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.include_router(router)
    install_error_handlers(app)
    app.state.services = services
    return app
