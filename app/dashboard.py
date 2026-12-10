from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()
PAGE = Path(__file__).parent / "static" / "index.html"

@router.get("/studio")
def studio():
    return FileResponse(PAGE)
