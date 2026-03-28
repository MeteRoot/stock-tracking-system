# main.py — FastAPI giriş noktası; ürün CRUD endpointleri

import io
from typing import Generator, Optional

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, UploadFile, File, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from models import MovementType, Product, SessionLocal, StockMovement, init_db

app = FastAPI(title="Stok Takip API", version="0.1.0")

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Prodüksiyonda gerçek domain ile sınırla
    allow_methods=["*"],
    allow_headers=["*"],
)
# ---------------------------------------------------------------------------
# Veritabanı bağımlılığı (Dependency Injection)
# ---------------------------------------------------------------------------

def get_db() -> Generator[Session, None, None]:
    """Her istek için ayrı bir DB oturumu açar; istek bitince kapatır."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Pydantic şemaları — istek / yanıt doğrulama
# ---------------------------------------------------------------------------

class ProductCreate(BaseModel):
    """Yeni ürün oluştururken beklenen alanlar."""
    sku: str = Field(..., max_length=50, examples=["ELMA-001"])
    name: str = Field(..., max_length=200, examples=["Elma (kg)"])
    description: str | None = Field(None, examples=["Kırmızı elma, kg başına"])
    current_stock: int = Field(0, ge=0, examples=[100])


class ProductOut(ProductCreate):
    """API yanıtında döndürülen ürün temsili (id dahil)."""
    id: int

    model_config = {"from_attributes": True}


class MoveStock(BaseModel):
    """Stok hareketi isteği için beklenen alanlar."""
    movement_type: MovementType = Field(..., examples=["IN"])
    quantity: int = Field(..., gt=0, examples=[50])       # Sıfırdan büyük olmalı
    notes: str | None = Field(None, examples=["Tedarikçi teslimati"])


class StockMovementOut(BaseModel):
    """Hareket kaydının API yanıtı."""
    id: int
    product_id: int
    movement_type: MovementType
    quantity: int
    created_at: str          # ISO 8601 formatında döndürülür
    notes: str | None
    updated_stock: int       # İşlem sonrası güncel stok miktarı

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Uygulama başlangıcı
# ---------------------------------------------------------------------------

@app.on_event("startup")
def startup_event():
    """Sunucu ayağa kalkarken veritabanı tablolarını oluşturur."""
    init_db()


# ---------------------------------------------------------------------------
# Endpointler
# ---------------------------------------------------------------------------

@app.get("/products", response_model=list[ProductOut], tags=["Ürünler"])
def list_products(
    search: Optional[str] = Query(None, description="Ürün adı veya SKU'da arama"),
    db: Session = Depends(get_db),
):
    """Tüm ürünleri listeler. `search` parametresi verilirse ad veya SKU'ya göre filtreler."""
    q = db.query(Product)
    if search:
        # Case-insensitive LIKE araması; % joker karakteri ile her iki tarafa genişletilir
        like = f"%{search}%"
        q = q.filter(
            Product.name.ilike(like) | Product.sku.ilike(like)
        )
    return q.all()


# ---------------------------------------------------------------------------
# Excel İçe Aktar — POST /products/import
# ---------------------------------------------------------------------------

@app.post("/products/import", tags=["Excel"])
async def import_products(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    .xlsx dosyasındaki ürünleri veritabanına aktarır.
    Beklenen sütunlar: sku, name, description (opsiyonel), current_stock (opsiyonel).
    SKU çakışması olan satırlar atlanır, geri kalanlar eklenir.
    """
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Yalnızca .xlsx dosyaları kabul edilir.")

    contents = await file.read()
    try:
        df = pd.read_excel(io.BytesIO(contents), dtype=str)  # Tüm sütunları string oku
    except Exception:
        raise HTTPException(status_code=400, detail="Excel dosyası okunamadı.")

    # Zorunlu sütunları kontrol et
    required = {"sku", "name"}
    if not required.issubset({c.lower() for c in df.columns}):
        raise HTTPException(status_code=400, detail=f"Excel'de şu sütunlar zorunludur: {required}")

    # Sütun adlarını küçük harfe normalize et
    df.columns = [c.lower().strip() for c in df.columns]

    added, skipped = 0, 0
    for _, row in df.iterrows():
        sku = str(row.get("sku", "")).strip()
        name = str(row.get("name", "")).strip()
        if not sku or not name:
            skipped += 1
            continue

        # SKU çakışması varsa satırı atla
        if db.query(Product).filter(Product.sku == sku).first():
            skipped += 1
            continue

        description = str(row["description"]).strip() if "description" in row and pd.notna(row["description"]) else None
        try:
            current_stock = int(float(row["current_stock"])) if "current_stock" in row and pd.notna(row["current_stock"]) else 0
        except (ValueError, TypeError):
            current_stock = 0

        db.add(Product(sku=sku, name=name, description=description, current_stock=max(0, current_stock)))
        added += 1

    db.commit()
    return {"added": added, "skipped": skipped}


# ---------------------------------------------------------------------------
# Excel Dışa Aktar — GET /products/export
# ---------------------------------------------------------------------------

@app.get("/products/export", tags=["Excel"])
def export_products(db: Session = Depends(get_db)):
    """Tüm ürünleri .xlsx formatında indirilebilir dosya olarak döndürür."""
    products = db.query(Product).all()

    rows = [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "description": p.description or "",
            "current_stock": p.current_stock,
        }
        for p in products
    ]

    df = pd.DataFrame(rows, columns=["id", "sku", "name", "description", "current_stock"])

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Ürünler")
    buffer.seek(0)

    headers = {"Content-Disposition": "attachment; filename=urunler.xlsx"}
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


@app.post(
    "/products",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Ürünler"],
)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    """Yeni bir ürün ekler. SKU benzersiz olmalıdır."""
    # Aynı SKU'ya sahip ürün var mı diye kontrol et
    if db.query(Product).filter(Product.sku == payload.sku).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.sku}' SKU'su zaten kullanımda.",
        )

    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)  # Veritabanı tarafından atanan id'yi al
    return product


@app.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Ürünler"])
def delete_product(product_id: int, db: Session = Depends(get_db)):
    """Verilen id'ye sahip ürünü siler."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"id={product_id} olan ürün bulunamadı.",
        )

    db.delete(product)
    db.commit()
    # 204 No Content — yanıt gövdesi dönmez


# ---------------------------------------------------------------------------
# Stok hareketi endpointi
# ---------------------------------------------------------------------------

@app.post(
    "/products/{product_id}/move",
    response_model=StockMovementOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Stok Hareketleri"],
)
def move_stock(product_id: int, payload: MoveStock, db: Session = Depends(get_db)):
    """
    Ürüne stok girişi (IN) veya çıkışı (OUT) yapar.
    - StockMovement tablosuna log kaydı oluşturur.
    - Product.current_stock değerini atomik olarak günceller.
    """
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"id={product_id} olan ürün bulunamadı.",
        )

    # OUT işleminde yeterli stok var mı kontrol et
    if payload.movement_type == MovementType.OUT:
        if product.current_stock < payload.quantity:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Yetersiz stok. Mevcut: {product.current_stock}, "
                    f"Talep edilen: {payload.quantity}."
                ),
            )
        product.current_stock -= payload.quantity
    else:  # IN
        product.current_stock += payload.quantity

    # Hareket kaydını oluştur
    movement = StockMovement(
        product_id=product_id,
        movement_type=payload.movement_type,
        quantity=payload.quantity,
        notes=payload.notes,
    )
    db.add(movement)

    # Her iki değişikliği (product + movement) tek transaction'da kaydet
    db.commit()
    db.refresh(movement)

    return StockMovementOut(
        id=movement.id,
        product_id=movement.product_id,
        movement_type=movement.movement_type,
        quantity=movement.quantity,
        created_at=movement.created_at.isoformat(),
        notes=movement.notes,
        updated_stock=product.current_stock,   # İşlem sonrası güncel stok
    )
