"""20 Turkish questions with gold SQL, grouped by difficulty (execution-accuracy benchmark)."""

REV = "SUM(k.adet * k.birim_fiyat * (1 - k.indirim_orani))"

EVAL = [
    # ---- kolay: tek tablo
    ("kolay", "Toplam kaç müşteri var?", "SELECT COUNT(*) FROM musteriler"),
    ("kolay", "Kaç sipariş iptal edildi?", "SELECT COUNT(*) FROM siparisler WHERE durum = 'İptal'"),
    ("kolay", "Ödeme yöntemlerine göre sipariş sayıları nedir?",
     "SELECT odeme_yontemi, COUNT(*) FROM siparisler GROUP BY odeme_yontemi"),
    ("kolay", "En pahalı 3 ürün hangileri?",
     "SELECT urun_adi, liste_fiyati FROM urunler ORDER BY liste_fiyati DESC LIMIT 3"),
    ("kolay", "Ortalama değerlendirme puanı kaç?", "SELECT ROUND(AVG(puan), 2) FROM degerlendirmeler"),
    ("kolay", "Hangi bölgede kaç müşteri var?", "SELECT bolge, COUNT(*) FROM musteriler GROUP BY bolge"),
    # ---- orta: join + aggregation
    ("orta", "Kategorilere göre toplam ciro nedir?",
     f"""SELECT c.kategori_adi, ROUND({REV}, 2) FROM siparis_kalemleri k
         JOIN siparisler s ON s.siparis_id = k.siparis_id JOIN urunler u ON u.urun_id = k.urun_id
         JOIN kategoriler c ON c.kategori_id = u.kategori_id WHERE s.durum = 'Teslim Edildi' GROUP BY c.kategori_adi"""),
    ("orta", "En çok ciro getiren 5 şehir hangileri?",
     f"""SELECT m.sehir, ROUND({REV}, 2) AS ciro FROM siparis_kalemleri k JOIN siparisler s ON s.siparis_id = k.siparis_id
         JOIN musteriler m ON m.musteri_id = s.musteri_id WHERE s.durum = 'Teslim Edildi'
         GROUP BY m.sehir ORDER BY ciro DESC LIMIT 5"""),
    ("orta", "En çok adet satılan 5 ürün hangileri?",
     """SELECT u.urun_adi, SUM(k.adet) AS adet FROM siparis_kalemleri k JOIN siparisler s ON s.siparis_id = k.siparis_id
        JOIN urunler u ON u.urun_id = k.urun_id WHERE s.durum = 'Teslim Edildi'
        GROUP BY u.urun_adi ORDER BY adet DESC LIMIT 5"""),
    ("orta", "Yaş gruplarına göre sipariş sayısı nedir?",
     """SELECT m.yas_grubu, COUNT(*) FROM siparisler s JOIN musteriler m ON m.musteri_id = s.musteri_id GROUP BY m.yas_grubu"""),
    ("orta", "2026 yılında aylık ciro nasıl değişti?",
     f"""SELECT strftime('%Y-%m', s.siparis_tarihi) AS ay, ROUND({REV}, 2) FROM siparis_kalemleri k
         JOIN siparisler s ON s.siparis_id = k.siparis_id
         WHERE s.durum = 'Teslim Edildi' AND strftime('%Y', s.siparis_tarihi) = '2026' GROUP BY ay ORDER BY ay"""),
    ("orta", "Kategorilere göre ortalama değerlendirme puanı nedir?",
     """SELECT c.kategori_adi, ROUND(AVG(d.puan), 2) FROM degerlendirmeler d
        JOIN siparis_kalemleri k ON k.siparis_id = d.siparis_id JOIN urunler u ON u.urun_id = k.urun_id
        JOIN kategoriler c ON c.kategori_id = u.kategori_id GROUP BY c.kategori_adi"""),
    ("orta", "Ödeme yöntemine göre iade oranı (yüzde) nedir?",
     """SELECT odeme_yontemi, ROUND(100.0 * SUM(durum = 'İade') / COUNT(*), 2) FROM siparisler GROUP BY odeme_yontemi"""),
    ("orta", "Kasım 2025'te kaç teslim edilmiş sipariş var?",
     """SELECT COUNT(*) FROM siparisler WHERE durum = 'Teslim Edildi' AND strftime('%Y-%m', siparis_tarihi) = '2025-11'"""),
    # ---- zor: subquery / CTE / window
    ("zor", "Ortalama sepet tutarı (teslim edilmiş sipariş başına ciro) kaç TL?",
     f"""SELECT ROUND(AVG(t), 2) FROM (SELECT {REV} AS t FROM siparis_kalemleri k
         JOIN siparisler s ON s.siparis_id = k.siparis_id WHERE s.durum = 'Teslim Edildi' GROUP BY s.siparis_id)"""),
    ("zor", "Hiç sipariş vermemiş kaç müşteri var?",
     "SELECT COUNT(*) FROM musteriler WHERE musteri_id NOT IN (SELECT musteri_id FROM siparisler)"),
    ("zor", "En çok harcama yapan 5 müşterinin ID'si ve toplam harcaması nedir?",
     f"""SELECT s.musteri_id, ROUND({REV}, 2) AS harcama FROM siparis_kalemleri k JOIN siparisler s ON s.siparis_id = k.siparis_id
         WHERE s.durum = 'Teslim Edildi' GROUP BY s.musteri_id ORDER BY harcama DESC LIMIT 5"""),
    ("zor", "Birden fazla sipariş veren müşterilerin oranı yüzde kaç?",
     """SELECT ROUND(100.0 * SUM(n > 1) / COUNT(*), 2) FROM (SELECT musteri_id, COUNT(*) AS n FROM siparisler GROUP BY musteri_id)"""),
    ("zor", "Her kategoride en çok ciro getiren ürün hangisi?",
     f"""WITH r AS (SELECT c.kategori_adi, u.urun_adi, {REV} AS ciro FROM siparis_kalemleri k
         JOIN siparisler s ON s.siparis_id = k.siparis_id JOIN urunler u ON u.urun_id = k.urun_id
         JOIN kategoriler c ON c.kategori_id = u.kategori_id WHERE s.durum = 'Teslim Edildi' GROUP BY c.kategori_adi, u.urun_adi),
         x AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY kategori_adi ORDER BY ciro DESC) AS rn FROM r)
         SELECT kategori_adi, urun_adi FROM x WHERE rn = 1"""),
    ("zor", "2026'da aylık ciro bir önceki aya göre yüzde kaç değişti?",
     f"""WITH m AS (SELECT strftime('%Y-%m', s.siparis_tarihi) AS ay, {REV} AS ciro FROM siparis_kalemleri k
         JOIN siparisler s ON s.siparis_id = k.siparis_id WHERE s.durum = 'Teslim Edildi'
         AND strftime('%Y', s.siparis_tarihi) = '2026' GROUP BY ay)
         SELECT ay, ROUND(100.0 * (ciro - LAG(ciro) OVER (ORDER BY ay)) / LAG(ciro) OVER (ORDER BY ay), 2) FROM m ORDER BY ay"""),
]
