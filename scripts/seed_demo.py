from decimal import Decimal
from pathlib import Path
import sys
from typing import Dict, List, Tuple, Type

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.crud import (
    demographic as crud_demographic,
    franchise as crud_franchise,
    product as crud_product,
    publisher as crud_publisher,
    user as crud_user,
)
from app.crud.base import CatalogCRUD
from app.db.session import SessionLocal
from app.models.product import Product
from app.schemas.common import ProductType, UserRole
from app.schemas.demographic import DemographicCreate
from app.schemas.franchise import FranchiseCreate
from app.schemas.product import ProductCreate
from app.schemas.publisher import PublisherCreate
from app.schemas.user import UserCreate

DEMO_USERS: List[Tuple[str, str, UserRole]] = [
    ("admin@comicstore.com", "Admin123!", UserRole.ADMIN),
    ("empleado@comicstore.com", "Empleado123!", UserRole.EMPLEADO),
    ("cliente@comicstore.com", "Cliente123!", UserRole.CLIENTE),
]

DEMO_PUBLISHERS = ["Editorial Ivrea", "Panini Manga", "OVNI Press", "DC Comics"]
DEMO_FRANCHISES = ["Chainsaw Man", "Dragon Ball", "Batman", "One Piece"]
DEMO_DEMOGRAPHICS = ["Shonen", "Seinen", "Shojo", "Superhéroes"]


def _seed_users(db: Session) -> int:
    created = 0
    for email, password, rol in DEMO_USERS:
        if crud_user.get_by_email(db, email) is None:
            crud_user.create(
                db,
                UserCreate(email=email, password=password, rol=rol, activo=True),
            )
            created += 1
    return created


def _seed_catalog(
    db: Session,
    crud_repo: CatalogCRUD,
    schema_cls: Type[BaseModel],
    names: List[str],
) -> Tuple[Dict[str, int], int]:
    mapping: Dict[str, int] = {}
    created = 0
    for name in names:
        existing = crud_repo.get_by_name(db, name)
        if existing is None:
            existing = crud_repo.create(db, schema_cls(nombre=name))
            created += 1
        mapping[name] = existing.id
    return mapping, created


def _seed_products(
    db: Session,
    publishers: Dict[str, int],
    franchises: Dict[str, int],
    demographics: Dict[str, int],
) -> int:
    sample_products: List[ProductCreate] = [
        ProductCreate(
            titulo_nombre="Chainsaw Man Vol. 1",
            descripcion="Tomo inicial de la serie de Tatsuki Fujimoto.",
            precio_venta=Decimal("8500.00"),
            stock_actual=15,
            tipo_producto=ProductType.MANGA,
            id_franquicia=franchises["Chainsaw Man"],
            numero_tomo="1",
            id_editorial=publishers["Editorial Ivrea"],
            id_demografia=demographics["Shonen"],
            isbn="978-987-807-000-1",
            marca_fabricante=None,
        ),
        ProductCreate(
            titulo_nombre="Dragon Ball Color Vol. 1",
            descripcion="Edición a todo color del clásico de Akira Toriyama.",
            precio_venta=Decimal("12900.00"),
            stock_actual=10,
            tipo_producto=ProductType.MANGA,
            id_franquicia=franchises["Dragon Ball"],
            numero_tomo="1",
            id_editorial=publishers["Editorial Ivrea"],
            id_demografia=demographics["Shonen"],
            isbn="978-987-807-001-8",
            marca_fabricante=None,
        ),
        ProductCreate(
            titulo_nombre="Batman: Año Uno",
            descripcion="Clásico del cómic norteamericano por Frank Miller.",
            precio_venta=Decimal("14500.00"),
            stock_actual=2,
            tipo_producto=ProductType.COMIC,
            id_franquicia=franchises["Batman"],
            numero_tomo="Tomo Único",
            id_editorial=publishers["OVNI Press"],
            id_demografia=demographics["Superhéroes"],
            isbn="978-987-724-401-2",
            marca_fabricante=None,
        ),
        ProductCreate(
            titulo_nombre="Figura Goku Super Saiyan",
            descripcion="Figura articulada coleccionable de 15 cm.",
            precio_venta=Decimal("45000.00"),
            stock_actual=5,
            tipo_producto=ProductType.FIGURA,
            id_franquicia=franchises["Dragon Ball"],
            numero_tomo=None,
            id_editorial=None,
            id_demografia=None,
            isbn=None,
            marca_fabricante="Bandai Spirits",
        ),
    ]

    created = 0
    for item in sample_products:
        exists = None
        if item.isbn:
            exists = crud_product.get_by_isbn(db, item.isbn)
        if exists is None:
            exists = (
                db.query(Product)
                .filter(func.lower(Product.titulo_nombre) == item.titulo_nombre.lower())
                .first()
            )
        if exists is None:
            crud_product.create(db, item)
            created += 1
    return created


def seed_demo() -> None:
    """Crea usuarios y catálogo demo de forma idempotente."""
    db = SessionLocal()
    try:
        users_created = _seed_users(db)
        publishers, pub_created = _seed_catalog(db, crud_publisher, PublisherCreate, DEMO_PUBLISHERS)
        franchises, fran_created = _seed_catalog(db, crud_franchise, FranchiseCreate, DEMO_FRANCHISES)
        demographics, demo_created = _seed_catalog(db, crud_demographic, DemographicCreate, DEMO_DEMOGRAPHICS)
        products_created = _seed_products(db, publishers, franchises, demographics)
        print(
            "Seed demo completado: "
            f"usuarios={users_created}, editoriales={pub_created}, "
            f"franquicias={fran_created}, demografias={demo_created}, "
            f"productos={products_created} creados."
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo()
