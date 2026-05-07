from __future__ import annotations

from pydantic import BaseModel, Field

from .AbstractBaseResource import AbstractBaseResource
from ..services.MySQLDataService import MySQLDataService

PK_SEP = "|"


class OrderDetail(BaseModel):
    orderNumber: int | None = None
    productCode: str = ""
    quantityOrdered: int = 0
    priceEach: float = 0.0
    orderLineNumber: int = 0


class OrderDetailCollection(BaseModel):
    items: list[OrderDetail] = Field(default_factory=list)


class OrderDetailsResource(AbstractBaseResource):
    def __init__(self, config: dict | None = None) -> None:
        super().__init__(dict(config or {}))
        self._service = MySQLDataService({
            "table": "orderdetails",
            "primary_key_fields": ["orderNumber", "productCode"],
            "pk_separator": PK_SEP,
        })

    @staticmethod
    def encode_pk(order_number: int | str, product_code: str) -> str:
        return f"{order_number}{PK_SEP}{product_code}"

    def get(self, template: dict) -> OrderDetailCollection:
        rows = self._service.retrieveByTemplate(template)
        return OrderDetailCollection(items=[OrderDetail.model_validate(r) for r in rows])

    def get_by_id(self, id: str) -> OrderDetail:  # noqa: A002
        row = self._service.retrieveByPrimaryKey(str(id))
        if not row:
            raise ValueError(f"No orderdetails row with PK {id!r}")
        return OrderDetail.model_validate(row)

    def post(self, new_data: OrderDetail) -> str:
        return self._service.create(new_data.model_dump(exclude_none=True))

    def delete(self, id: str) -> int:  # noqa: A002
        return self._service.deleteByPrimaryKey(str(id))

    def put(self, character_id: str, new_data: OrderDetail) -> int:
        data = new_data.model_dump(exclude_none=True)
        data.pop("orderNumber", None)
        data.pop("productCode", None)
        return self._service.updateByPrimaryKey(character_id, data)
