// app.js — FastAPI arka ucuyla Fetch API üzerinden haberleşir.
// Tüm DOM manipülasyonu ve API çağrıları buradan yönetilir.

const API = "http://127.0.0.1:8000"; // FastAPI sunucu adresi

// ---------------------------------------------------------------------------
// Yardımcı: Toast bildirimi
// ---------------------------------------------------------------------------
function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  const icon = type === "success" ? "bi-check-circle-fill" : "bi-exclamation-triangle-fill";

  const el = document.createElement("div");
  el.className = `toast-msg ${type}`;
  el.innerHTML = `<i class="bi ${icon}"></i> ${message}`;
  container.appendChild(el);

  // 3 saniye sonra kaldır
  setTimeout(() => el.remove(), 3000);
}

// ---------------------------------------------------------------------------
// Yardımcı: API durum göstergesi (topbar pill)
// ---------------------------------------------------------------------------
function setApiStatus(ok) {
  const pill = document.getElementById("api-status");
  if (ok) {
    pill.textContent = "● API bağlı";
    pill.style.color = "var(--accent)";
    pill.style.borderColor = "var(--accent-dim)";
  } else {
    pill.textContent = "● API bağlanamıyor";
    pill.style.color = "var(--danger)";
    pill.style.borderColor = "var(--danger)";
  }
}

// ---------------------------------------------------------------------------
// Ürünleri yükle ve tabloya / select'e yaz
// search parametresi verilirse GET /products?search=... ile filtreler
// ---------------------------------------------------------------------------
async function loadProducts(search = "") {
  try {
    const url = search
      ? `${API}/products?search=${encodeURIComponent(search)}`
      : `${API}/products`;
    const res = await fetch(url);
    if (!res.ok) throw new Error("Sunucu hatası");

    const products = await res.json();
    setApiStatus(true);
    renderTable(products);
    // select'i her zaman tüm ürünlerle doldur (arama filtresi select'i etkilemesin)
    if (!search) renderSelect(products);
  } catch (err) {
    setApiStatus(false);
    console.error(err);
  }
}

// Kullanıcı yazdıkça API'ye çok fazla istek gitmemesi için 300ms debounce
let searchTimer;
document.getElementById("search-input").addEventListener("keyup", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadProducts(e.target.value.trim()), 300);
});

function renderTable(products) {
  const tbody = document.getElementById("product-tbody");

  if (products.length === 0) {
    tbody.innerHTML = `
      <tr><td colspan="5">
        <div class="empty-state">
          <i class="bi bi-inbox"></i>
          Henüz ürün yok. Sağdaki formdan eklemeye başlayın.
        </div>
      </td></tr>`;
    return;
  }

  tbody.innerHTML = products.map(p => {
    const stockClass = p.current_stock <= 5 ? "stock-low" : "stock-ok";
    return `
      <tr>
        <td><span class="sku-badge">${escHtml(p.sku)}</span></td>
        <td>${escHtml(p.name)}</td>
        <td style="color:var(--muted);font-size:.82rem">${escHtml(p.description ?? "—")}</td>
        <td style="text-align:right">
          <span class="stock-num ${stockClass}">${p.current_stock}</span>
        </td>
        <td>
          <button class="btn-del" title="Sil" onclick="deleteProduct(${p.id}, '${escHtml(p.name)}')">
            <i class="bi bi-trash3"></i>
          </button>
        </td>
      </tr>`;
  }).join("");
}

function renderSelect(products) {
  const sel = document.getElementById("move-product-id");
  const current = sel.value; // Seçili değeri koru
  sel.innerHTML = `<option value="">— Ürün seçin —</option>` +
    products.map(p =>
      `<option value="${p.id}" ${p.id == current ? "selected" : ""}>
        ${escHtml(p.sku)} — ${escHtml(p.name)} (${p.current_stock} adet)
      </option>`
    ).join("");
}

// ---------------------------------------------------------------------------
// Ürün ekle (POST /products)
// ---------------------------------------------------------------------------
document.getElementById("form-add-product").addEventListener("submit", async (e) => {
  e.preventDefault();

  const sku   = document.getElementById("new-sku").value.trim();
  const name  = document.getElementById("new-name").value.trim();
  const desc  = document.getElementById("new-desc").value.trim();
  const stock = parseInt(document.getElementById("new-stock").value, 10) || 0;

  if (!sku || !name) {
    showToast("SKU ve ürün adı zorunludur.", "error");
    return;
  }

  try {
    const res = await fetch(`${API}/products`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sku, name, description: desc || null, current_stock: stock }),
    });

    if (res.status === 409) {
      showToast(`'${sku}' SKU'su zaten kullanımda.`, "error");
      return;
    }
    if (!res.ok) throw new Error("Ürün eklenemedi");

    const newProduct = await res.json();
    showToast(`'${newProduct.name}' eklendi.`);
    e.target.reset();               // Formu temizle
    document.getElementById("new-stock").value = "0";
    loadProducts();                 // Tabloyu yenile
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ---------------------------------------------------------------------------
// Ürün sil (DELETE /products/{id})
// ---------------------------------------------------------------------------
async function deleteProduct(id, name) {
  if (!confirm(`'${name}' ürününü silmek istediğinize emin misiniz?`)) return;

  try {
    const res = await fetch(`${API}/products/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Silme başarısız");

    showToast(`'${name}' silindi.`);
    loadProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// Stok hareketi (POST /products/{id}/move)
// ---------------------------------------------------------------------------
document.getElementById("form-move-stock").addEventListener("submit", async (e) => {
  e.preventDefault();

  const productId = document.getElementById("move-product-id").value;
  const type      = document.getElementById("move-type").value;
  const qty       = parseInt(document.getElementById("move-qty").value, 10);
  const notes     = document.getElementById("move-notes").value.trim();

  if (!productId) {
    showToast("Lütfen bir ürün seçin.", "error");
    return;
  }
  if (!qty || qty < 1) {
    showToast("Miktar en az 1 olmalıdır.", "error");
    return;
  }

  try {
    const res = await fetch(`${API}/products/${productId}/move`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movement_type: type, quantity: qty, notes: notes || null }),
    });

    if (res.status === 422) {
      const err = await res.json();
      showToast(err.detail ?? "Yetersiz stok.", "error");
      return;
    }
    if (!res.ok) throw new Error("Hareket kaydedilemedi");

    const result = await res.json();
    const dir = type === "IN" ? "girişi" : "çıkışı";
    showToast(`${qty} adet stok ${dir} yapıldı. Güncel stok: ${result.updated_stock}`);
    e.target.reset();
    document.getElementById("move-qty").value = "1";
    loadProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
});

// ---------------------------------------------------------------------------
// Excel İçe Aktar — POST /products/import
// ---------------------------------------------------------------------------
async function importExcel(input) {
  const file = input.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch(`${API}/products/import`, {
      method: "POST",
      body: formData,   // Content-Type header'ı tarayıcı otomatik ayarlar
    });

    if (!res.ok) {
      const err = await res.json();
      showToast(err.detail ?? "İçe aktarma başarısız.", "error");
      return;
    }

    const result = await res.json();
    showToast(`İçe aktarıldı: ${result.added} eklendi, ${result.skipped} atlandı.`);
    loadProducts();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    input.value = ""; // Aynı dosya tekrar seçilebilsin diye sıfırla
  }
}

// ---------------------------------------------------------------------------
// Excel Dışa Aktar — GET /products/export
// ---------------------------------------------------------------------------
async function exportExcel() {
  try {
    const res = await fetch(`${API}/products/export`);
    if (!res.ok) throw new Error("Dışa aktarma başarısız.");

    // Tarayıcıya dosya indirme talimatı ver
    const blob = await res.blob();
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = "urunler.xlsx";
    a.click();
    URL.revokeObjectURL(url);   // Bellek temizliği

    showToast("Excel dosyası indirildi.");
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// XSS koruması: kullanıcı verisini HTML'e yazarken escape et
// ---------------------------------------------------------------------------
function escHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ---------------------------------------------------------------------------
// Sayfa açıldığında veriyi çek
// ---------------------------------------------------------------------------
loadProducts();
