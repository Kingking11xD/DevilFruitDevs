from pydantic import BaseModel, Field, StrictBool


class Driver(BaseModel):
    """Represent a driver available for delivery assignment."""
    id: int = Field(strict=True, gt=0)
    name: str = Field(min_length=1, max_length=100)
    active: StrictBool
