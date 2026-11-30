from pydantic import BaseModel, Field


class Driver(BaseModel):
    """Represent a driver available for delivery assignment."""
    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=100)
    active: bool
