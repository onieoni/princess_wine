"""매장에서 찾아보기 (M8): 병 사진으로 라벨을 읽고, 그 와인에 대한 내 기록을 돌려준다.
기록·사진·와인은 만들지 않는다. 사진은 임시 파일로만 쓰고 바로 지운다."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from PIL import Image

from ..schemas import LabelRead, LookupOut
from ..services import images  # noqa: F401  HEIC 사진도 열 수 있게 (register_heif_opener)
from ..services.pipeline import traced_call
from ..services.wines import related_wines, tastings_by_wine
from .deps import SessionDep, SettingsDep
from .serialize import lookup_match
from .uploads import _check_size, _upload_size

router = APIRouter(prefix="/api", tags=["lookup"])


@router.post("/lookup", response_model=LookupOut)
def lookup(request: Request, session: SessionDep, settings: SettingsDep,
           file: Annotated[UploadFile, File()]) -> LookupOut:
    reader = request.app.state.providers.label_reader
    if reader is None:
        raise HTTPException(503, "지금은 라벨을 읽을 수 없어요 (맥미니의 AI 설정 확인)")
    _check_size(_upload_size(file), settings.max_upload_bytes, settings.max_upload_mb)

    lookup_id = f"lookup-{uuid.uuid4()}"
    tmp_dir = settings.data_path / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    path = tmp_dir / f"{lookup_id}.img"
    try:
        with path.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                out.write(chunk)
        try:
            with Image.open(path) as image:
                image.verify()
        except Exception as exc:
            raise HTTPException(415, "이미지 파일이 아닙니다") from exc
        try:
            info = traced_call(session, "lookup", lookup_id, reader, lambda: reader.read_label(path))
        except Exception as exc:
            session.commit()  # 실패도 사용량에 남긴다 (traced_call이 따로 기록)
            raise HTTPException(502, "라벨을 읽는 중에 문제가 생겼어요. 다시 찍어 주세요.") from exc
        session.commit()  # AI 사용량 기록
    finally:
        path.unlink(missing_ok=True)

    if not (info.name and info.name.strip()):
        return LookupOut(label=None, exact=None, other_vintages=[], similar=[])

    related = related_wines(session, info.producer, info.name, info.vintage)
    wines = [w for w in (related.exact, *related.other_vintages, *(w for w, _ in related.similar)) if w is not None]
    by_wine = tastings_by_wine(session, [w.id for w in wines])
    return LookupOut(
        label=LabelRead(name=info.name, producer=info.producer, vintage=info.vintage, country=info.country,
                        region=info.region, grapes=list(info.grapes), type=info.type),
        exact=lookup_match(session, related.exact, by_wine.get(related.exact.id, [])) if related.exact else None,
        other_vintages=[lookup_match(session, w, by_wine.get(w.id, [])) for w in related.other_vintages],
        similar=[lookup_match(session, w, by_wine.get(w.id, [])) for w, _ in related.similar],
    )
