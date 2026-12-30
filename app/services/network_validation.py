from app.repositories import DataRepository
from app.schemas.modeling import BuilderInput


class FacilityOnlyNetworkError(Exception):
    pass


async def validate_access_technologies(
    input_data: BuilderInput, repository: DataRepository
) -> None:
    # The model only uses technologies paired with a sector count at the same location.
    network_types = {
        name
        for location in input_data.locations
        for name, _ in zip(location.network_type, location.sectors, strict=False)
    }
    if not network_types:
        return

    facility_types = await repository.network_types_for_family("PAF")
    if network_types.issubset(facility_types):
        raise FacilityOnlyNetworkError(
            "A network needs at least one access technology other than a Public Access Facility."
        )
