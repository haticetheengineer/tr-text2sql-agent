"""Builds a reproducible Turkish e-commerce SQLite database (synthetic, no real people)."""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "eticaret.db"

CITIES = {"İstanbul": "Marmara", "Ankara": "İç Anadolu", "İzmir": "Ege", "Bursa": "Marmara", "Antalya": "Akdeniz",
          "Konya": "İç Anadolu", "Adana": "Akdeniz", "Kayseri": "İç Anadolu", "Nevşehir": "İç Anadolu",
          "Trabzon": "Karadeniz", "Samsun": "Karadeniz", "Gaziantep": "Güneydoğu Anadolu",
          "Diyarbakır": "Güneydoğu Anadolu", "Erzurum": "Doğu Anadolu", "Eskişehir": "İç Anadolu"}
CITY_W = [30, 14, 10, 6, 6, 5, 4, 3, 2, 3, 3, 4, 3, 2, 3]
CATEGORIES = {
    "Elektronik": [("Kablosuz Kulaklık", 1499), ("Akıllı Saat", 3299), ("Powerbank 20000mAh", 899), ("Bluetooth Hoparlör", 1199), ("Laptop Çantası", 649)],
    "Ev & Yaşam": [("Kahve Makinesi", 2799), ("Nevresim Takımı", 1099), ("Robot Süpürge", 8999), ("Masa Lambası", 459), ("Tencere Seti", 2399)],
    "Moda": [("Spor Ayakkabı", 1899), ("Kışlık Mont", 2999), ("Kot Pantolon", 899), ("Deri Cüzdan", 549), ("Güneş Gözlüğü", 1299)],
    "Kozmetik": [("Nemlendirici Krem", 399), ("Parfüm 50ml", 1499), ("Şampuan Seti", 299), ("Ruj", 249), ("Güneş Kremi", 459)],
    "Kitap & Hobi": [("Roman", 189), ("Yapboz 1000 Parça", 349), ("Boya Seti", 279), ("Satranç Takımı", 599), ("Ajanda 2027", 229)],
    "Spor": [("Yoga Matı", 399), ("Dambıl Seti", 1299), ("Koşu Bandı", 14999), ("Termos", 349), ("Bisiklet Kaskı", 899)],
}
PAYMENT = ["Kredi Kartı", "Banka Kartı", "Havale/EFT", "Kapıda Ödeme"]
PAYMENT_W = [60, 20, 8, 12]
STATUS = ["Teslim Edildi", "Kargoda", "İptal", "İade"]
STATUS_W = [82, 6, 7, 5]


def build(path: Path = DB_PATH, seed: int = 42, n_customers: int = 1200, n_orders: int = 6000) -> Path:
    rnd = random.Random(seed)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    cur = con.cursor()
    cur.executescript("""
    CREATE TABLE musteriler (
        musteri_id INTEGER PRIMARY KEY, sehir TEXT, bolge TEXT, kayit_tarihi DATE,
        cinsiyet TEXT, yas_grubu TEXT);
    CREATE TABLE kategoriler (kategori_id INTEGER PRIMARY KEY, kategori_adi TEXT);
    CREATE TABLE urunler (
        urun_id INTEGER PRIMARY KEY, urun_adi TEXT, kategori_id INTEGER REFERENCES kategoriler(kategori_id),
        liste_fiyati REAL);
    CREATE TABLE siparisler (
        siparis_id INTEGER PRIMARY KEY, musteri_id INTEGER REFERENCES musteriler(musteri_id),
        siparis_tarihi DATE, durum TEXT, odeme_yontemi TEXT, kargo_ucreti REAL);
    CREATE TABLE siparis_kalemleri (
        kalem_id INTEGER PRIMARY KEY, siparis_id INTEGER REFERENCES siparisler(siparis_id),
        urun_id INTEGER REFERENCES urunler(urun_id), adet INTEGER, birim_fiyat REAL, indirim_orani REAL);
    CREATE TABLE degerlendirmeler (
        degerlendirme_id INTEGER PRIMARY KEY, siparis_id INTEGER REFERENCES siparisler(siparis_id),
        puan INTEGER, yorum_tarihi DATE);
    """)
    for i, k in enumerate(CATEGORIES, 1):
        cur.execute("INSERT INTO kategoriler VALUES (?,?)", (i, k))
    pid = 0
    prods = []
    for i, (k, items) in enumerate(CATEGORIES.items(), 1):
        for name, price in items:
            pid += 1
            cur.execute("INSERT INTO urunler VALUES (?,?,?,?)", (pid, name, i, price))
            prods.append((pid, price, k))
    start = date(2025, 1, 1)
    cities = list(CITIES)
    for c in range(1, n_customers + 1):
        city = rnd.choices(cities, CITY_W)[0]
        cur.execute("INSERT INTO musteriler VALUES (?,?,?,?,?,?)", (
            c, city, CITIES[city], str(start - timedelta(days=rnd.randint(0, 900))),
            rnd.choice(["Kadın", "Erkek"]), rnd.choices(["18-24", "25-34", "35-44", "45-54", "55+"], [18, 34, 24, 14, 10])[0]))
    kalem = 0
    span = (date(2026, 11, 30) - start).days
    for o in range(1, n_orders + 1):
        d = start + timedelta(days=rnd.randint(0, span))
        # seasonality: extra orders in November (Black Friday)
        if rnd.random() < 0.12:
            d = date(rnd.choice([2025, 2026]), 11, rnd.randint(1, 30))
        status = rnd.choices(STATUS, STATUS_W)[0]
        pay = rnd.choices(PAYMENT, PAYMENT_W)[0]
        cur.execute("INSERT INTO siparisler VALUES (?,?,?,?,?,?)", (
            o, rnd.randint(1, n_customers), str(d), status, pay, rnd.choice([0, 0, 0, 29.9, 39.9, 49.9])))
        for _ in range(rnd.choices([1, 2, 3, 4], [55, 28, 12, 5])[0]):
            kalem += 1
            p_id, price, _k = rnd.choice(prods)
            disc = rnd.choices([0, 0.05, 0.1, 0.2, 0.3], [50, 15, 15, 12, 8])[0]
            if d.month == 11 and rnd.random() < 0.5:
                disc = max(disc, 0.25)
            cur.execute("INSERT INTO siparis_kalemleri VALUES (?,?,?,?,?,?)", (
                kalem, o, p_id, rnd.choices([1, 2, 3], [80, 15, 5])[0], price, disc))
        if status == "Teslim Edildi" and rnd.random() < 0.6:
            puan = rnd.choices([1, 2, 3, 4, 5], [5, 6, 14, 33, 42])[0]
            cur.execute("INSERT INTO degerlendirmeler (siparis_id, puan, yorum_tarihi) VALUES (?,?,?)",
                        (o, puan, str(d + timedelta(days=rnd.randint(3, 20)))))
    con.commit()
    con.close()
    return path


SCHEMA_NOTES = """
- Ciro (gelir) = SUM(siparis_kalemleri.adet * siparis_kalemleri.birim_fiyat * (1 - siparis_kalemleri.indirim_orani)).
- Aksi söylenmedikçe ciro ve satış hesaplarında yalnızca durum = 'Teslim Edildi' olan siparişler sayılır.
- Tarihler 'YYYY-MM-DD' metni olarak tutulur; ay için strftime('%Y-%m', siparis_tarihi) kullan.
- siparisler.durum değerleri: 'Teslim Edildi', 'Kargoda', 'İptal', 'İade'.
- siparisler.odeme_yontemi değerleri: 'Kredi Kartı', 'Banka Kartı', 'Havale/EFT', 'Kapıda Ödeme'.
- degerlendirmeler.puan 1-5 arasıdır.
- Veri dönemi: 2025-01-01 ile 2026-11-30 arası.
""".strip()


def schema_text(path: Path = DB_PATH) -> str:
    con = sqlite3.connect(path)
    parts = []
    for (name, sql) in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"):
        rows = con.execute(f"SELECT * FROM {name} LIMIT 2").fetchall()
        parts.append(f"{sql};\n-- örnek satırlar: {rows}")
    con.close()
    return "\n\n".join(parts) + "\n\nNotlar:\n" + SCHEMA_NOTES


if __name__ == "__main__":
    print(build())
