from pydantic import BaseModel, Field


class RestaurantRevenue(BaseModel):
    restaurant_id: int = Field(gt=0)
    restaurant_name: str
    revenue: int = Field(ge=0, description="Delivered order totals in whole Berries")


class TopItem(BaseModel):
    menu_item_id: int = Field(gt=0)
    name: str
    quantity: int = Field(gt=0, description="Units ordered in delivered orders")


class OrderCounts(BaseModel):
    placed: int = Field(ge=0)
    preparing: int = Field(ge=0)
    ready: int = Field(ge=0)
    out_for_delivery: int = Field(ge=0)
    delivered: int = Field(ge=0)
    cancelled: int = Field(ge=0)
