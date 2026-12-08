from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def health_check():
    return {"status": "ok", "service": "sola-backend", "version": "3.1.0"}
