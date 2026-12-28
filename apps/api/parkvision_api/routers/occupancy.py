from fastapi import APIRouter, Response

from parkvision_api.dependencies import Repository, StaleAfter
from parkvision_api.schemas.business import LatestResponse
from parkvision_api.services import parking

router = APIRouter(tags=["Occupancy"])


@router.get(
    "/cameras/{id}/occupancy",
    response_model=LatestResponse,
    responses={204: {"description": "No stored capture"}},
)
def occupancy(id: str, repo: Repository, response: Response, timeout: StaleAfter):
    """Last stored snapshot. Freshness is unknown without a worker signal."""
    result = parking.latest(repo, id, timeout)
    if result is None:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    return result
