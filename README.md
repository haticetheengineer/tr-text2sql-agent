# Türkçe Text-to-SQL Ajanı

Türkçe doğal dildeki soruyu SQL'e çeviren, sorguyu salt okunur modda çalıştıran, hata alırsa hata mesajını okuyup **kendini düzelten** ve sonucu tablo, otomatik grafik ve kısa Türkçe açıklama olarak sunan bir LLM ajanı.

**Canlı demo:** [_(Streamlit Cloud linki buraya)_](https://tr-text2sql-agent.streamlit.app/)

## Özellikler
- **LLM:** Google Gemini (2.5 Flash / Flash-Lite / Pro), sıcaklık 0
- **Kendini düzeltme döngüsü:** SQL hatası, önceki sorguyla birlikte modele geri verilir; en fazla N deneme
- **İki katmanlı güvenlik:** (1) metin kontrolü: yalnızca tek bir SELECT/WITH ifadesi; (2) veritabanı salt okunur açılır ve SQLite authorizer yalnızca okuma işlemlerine izin verir. 5 sn zaman aşımı, 500 satır sınırı
- **Şema bağlamı:** Tablo tanımları, örnek satırlar ve iş kuralları (ciro formülü, durum değerleri) prompta eklenir
- **Otomatik görselleştirme:** Zaman serisi için çizgi, kategori için sütun grafiği
- **Değerlendirme:** 20 soruluk Türkçe test seti (6 kolay, 8 orta, 6 zor), execution accuracy
- **Kota koruması:** Herkese açık demoda oturum başına soru sınırı

## Veritabanı
Sentetik ve tekrar üretilebilir bir Türkçe e-ticaret veritabanı (`db.py`, seed=42). Gerçek kişi verisi içermez.

| Tablo | Satır |
|---|---|
| musteriler | 1.200 |
| kategoriler / urunler | 6 / 30 |
| siparisler | 6.000 |
| siparis_kalemleri | ~10.000 |
| degerlendirmeler | ~2.900 |

## Sonuçlar
| Model | Genel | Kolay | Orta | Zor |
|---|---|---|---|---|
| gemini-2.5-flash | _çalıştırınca doldur_ | | | |

Execution accuracy: Üretilen sorgunun sonucu, altın sorgunun sonucuyla (satır sırası ve sütun adları göz ardı edilerek) aynıysa doğru sayılır.

## Çalıştırma
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mkdir -p .streamlit && cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # anahtarı yaz
streamlit run app.py
```
Veritabanı ilk çalıştırmada otomatik oluşturulur.

## Dosyalar
- `agent.py`: prompt, SQL üretimi, doğrulama, salt okunur çalıştırma, kendini düzeltme, değerlendirme metriği
- `db.py`: sentetik veritabanı üretimi ve şema metni
- `eval_set.py`: 20 soru ve altın SQL'ler
- `app.py`: Streamlit arayüzü
