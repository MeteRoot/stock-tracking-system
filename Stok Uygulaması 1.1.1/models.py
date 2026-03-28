# models.py — Veritabanı modelleri (SQLAlchemy ORM)

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    create_engine, Column, DateTime, Enum, ForeignKey,
    Integer, String, Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

# SQLite veritabanı dosyası; aynı dizinde "stock.db" olarak oluşturulur
DATABASE_URL = "sqlite:///./stock.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # SQLite için gerekli
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class Product(Base):
    """Ürün tablosu — stoktaki her ürünü temsil eder."""

    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(50), unique=True, nullable=False, index=True)  # Stok kodu
    name = Column(String(200), nullable=False)                          # Ürün adı
    description = Column(Text, nullable=True)                           # Açıklama (isteğe bağlı)
    current_stock = Column(Integer, default=0, nullable=False)          # Mevcut stok adedi

    # Bu ürüne ait tüm hareket kayıtlarına kolay erişim
    movements = relationship("StockMovement", back_populates="product", cascade="all, delete-orphan")


class MovementType(str, enum.Enum):
    """Stok hareketi yönü: giriş veya çıkış."""
    IN = "IN"
    OUT = "OUT"


class StockMovement(Base):
    """Stok hareket logu — her giriş/çıkış işleminin kaydını tutar."""

    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    movement_type = Column(Enum(MovementType), nullable=False)          # "IN" veya "OUT"
    quantity = Column(Integer, nullable=False)                           # İşlem miktarı (her zaman pozitif)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )                                                                    # İşlem zamanı (UTC)
    notes = Column(Text, nullable=True)                                  # İsteğe bağlı açıklama

    product = relationship("Product", back_populates="movements")


def init_db():
    """Uygulama ilk açıldığında tabloları oluşturur (varsa dokunmaz)."""
    Base.metadata.create_all(bind=engine)
