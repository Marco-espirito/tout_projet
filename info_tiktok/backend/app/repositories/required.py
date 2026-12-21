from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.errors import EditorialError


def required[T: Base](db: Session, model: type[T], identifier: int | tuple | None) -> T:
    value = db.get(model, identifier) if identifier is not None else None
    if value is None:
        raise EditorialError(f"Missing {model.__name__} record")
    return value
