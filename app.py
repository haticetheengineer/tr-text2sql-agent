import time

import pandas as pd
import plotly.express as px
import streamlit as st

import agent
import db
from eval_set import EVAL

st.set_page_config(page_title="Türkçe Text-to-SQL Ajanı", page_icon="🗄️", layout="wide")
SESSION_LIMIT = 25  # protects the shared API quota on the public demo


@st.cache_resource
def get_db():
    path = db.DB_PATH if db.DB_PATH.exists() else db.build()
    return path, db.schema_text(path)


DB, SCHEMA = get_db()
GOLD = {q: sql for _, q, sql in EVAL}

st.title("🗄️ Türkçe Text-to-SQL Ajanı")
st.caption("Türkçe soruyu SQL'e çevirir, salt-okunur modda çalıştırır, hata alırsa hatayı okuyup kendini düzeltir; "
           "sonucu tablo, grafik ve kısa Türkçe açıklama olarak verir. Veritabanı: sentetik e-ticaret verisi (6 tablo).")

with st.sidebar:
    st.header("LLM")
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:  # noqa: BLE001  (no secrets file locally)
        key = ""
    user_key = st.text_input("Gemini API anahtarı (opsiyonel)", type="password",
                             help="Boşsa sunucudaki anahtar kullanılır. aistudio.google.com'dan ücretsiz alınır.")
    key = user_key or key
    model = st.selectbox("Model", ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"])
    max_attempts = st.slider("Maksimum düzeltme denemesi", 1, 5, 3)
    if not key:
        st.warning("Anahtar yok: yalnızca örnek sorular hazır (altın) SQL ile çalışır.")
    st.header("Şema")
    with st.expander("Tablolar ve notlar"):
        st.code(SCHEMA, language="sql")

st.session_state.setdefault("used", 0)
st.session_state.setdefault("history", [])


def auto_chart(df: pd.DataFrame):
    if df is None or df.empty or df.shape[1] < 2 or len(df) < 2:
        return None
    x, y = df.columns[0], df.columns[-1]
    if not pd.api.types.is_numeric_dtype(df[y]):
        return None
    if df[x].astype(str).str.match(r"^\d{4}-\d{2}").all():
        return px.line(df, x=x, y=y, markers=True)
    if df[x].dtype == object and len(df) <= 30:
        return px.bar(df, x=x, y=y)
    return None


tab1, tab2, tab3 = st.tabs(["Soru sor", "Değerlendirme", "Nasıl çalışır"])

with tab1:
    examples = ["(kendi sorunu yaz)"] + [q for _, q, _ in EVAL]
    pick = st.selectbox("Örnek soru", examples)
    q = st.text_input("Soru", "" if pick == examples[0] else pick, placeholder="örn. Kasım 2025'te en çok satan kategori hangisi?")
    go = st.button("Sor", type="primary", disabled=not q)

    if go:
        if key and st.session_state.used >= SESSION_LIMIT:
            st.error(f"Bu oturumda {SESSION_LIMIT} soru sınırına ulaşıldı. Kendi API anahtarınızla devam edebilirsiniz.")
            st.stop()
        if key:
            llm = agent.gemini_llm(key, model)
            with st.spinner("SQL yazılıyor ve çalıştırılıyor..."):
                res = agent.ask(q, llm, DB, SCHEMA, max_attempts)
            st.session_state.used += 1
        elif q in GOLD:
            res = agent.Result(q, sql=GOLD[q], df=agent.run_sql(DB, GOLD[q]),
                               steps=[agent.Step(1, GOLD[q], rows=None)])
            res.steps[0].rows = len(res.df)
        else:
            st.info("Serbest soru için Gemini API anahtarı gerekir."); st.stop()

        if res.df is not None and key:
            try:
                res.explanation = agent.explain(agent.gemini_text(key, model), q, res.sql, res.df)
            except Exception as e:  # noqa: BLE001
                res.explanation = f"(Açıklama üretilemedi: {e})"
        st.session_state.history.insert(0, res)

    for i, res in enumerate(st.session_state.history[:5]):
        st.markdown(f"#### {res.question}")
        if res.error:
            st.error(f"{len(res.steps)} denemede çalışan sorgu üretilemedi. Son hata: {res.error}")
        else:
            if res.explanation:
                st.success(res.explanation)
            c1, c2 = st.columns([3, 2])
            with c1:
                st.dataframe(res.df, width="stretch", hide_index=True)
                fig = auto_chart(res.df)
                if fig is not None:
                    fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
                    st.plotly_chart(fig, width="stretch", key=f"fig{i}")
            with c2:
                st.code(res.sql, language="sql")
                st.download_button("CSV indir", res.df.to_csv(index=False).encode("utf-8"),
                                   f"sonuc_{i}.csv", key=f"dl{i}")
        if len(res.steps) > 1 or res.error:
            with st.expander(f"Ajan adımları ({len(res.steps)} deneme)"):
                for s in res.steps:
                    st.markdown(f"**Deneme {s.attempt}** — {'hata: ' + s.error if s.error else f'{s.rows} satır'}")
                    st.code(s.sql, language="sql")
        st.divider()

with tab2:
    st.markdown("**Execution accuracy:** Üretilen SQL'in sonucu, altın SQL'in sonucuyla (satır sırası ve sütun adları "
                "göz ardı edilerek) aynıysa doğru sayılır. 20 soru: 6 kolay, 8 orta, 6 zor.")
    if not key:
        st.info("Değerlendirme için Gemini API anahtarı gerekir.")
    elif st.button("Değerlendirmeyi çalıştır (20 LLM çağrısı ve üzeri)"):
        llm = agent.gemini_llm(key, model)
        rows, bar = [], st.progress(0.0)
        for i, (lvl, q, gold) in enumerate(EVAL):
            t = time.time()
            res = agent.ask(q, llm, DB, SCHEMA, max_attempts)
            ok = res.df is not None and agent.same_result(res.df, agent.run_sql(DB, gold))
            rows.append({"zorluk": lvl, "soru": q, "doğru": ok, "deneme": len(res.steps),
                         "kendini_düzeltti": len(res.steps) > 1 and res.df is not None,
                         "süre_sn": round(time.time() - t, 1), "sql": res.sql or res.error})
            bar.progress((i + 1) / len(EVAL))
        df = pd.DataFrame(rows)
        st.session_state["eval"] = df
    if "eval" in st.session_state:
        df = st.session_state["eval"]
        m = st.columns(4)
        m[0].metric("Genel doğruluk", f"{df['doğru'].mean():.0%}")
        for j, lvl in enumerate(["kolay", "orta", "zor"], 1):
            m[j].metric(lvl.capitalize(), f"{df[df.zorluk == lvl]['doğru'].mean():.0%}")
        st.caption(f"Kendini düzelterek doğru sonuca ulaşan: {int((df['kendini_düzeltti'] & df['doğru']).sum())} soru")
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("Sonuçları CSV indir", df.to_csv(index=False).encode("utf-8"), "degerlendirme.csv")

with tab3:
    st.markdown("""
1. **Şema bağlamı:** Tablo tanımları, örnek satırlar ve iş kuralları (ciro formülü, durum değerleri) prompta eklenir.
2. **SQL üretimi:** Gemini, sıcaklık 0 ile tek bir SELECT sorgusu yazar.
3. **Güvenlik (iki katman):** Sorgu metni kontrol edilir (yalnızca SELECT/WITH, tek ifade); veritabanı salt-okunur açılır ve
   SQLite authorizer yalnızca okuma işlemlerine izin verir. 5 saniye zaman aşımı ve 500 satır sınırı vardır.
4. **Kendini düzeltme:** Sorgu hata verirse hata mesajı ve önceki sorgu LLM'e geri verilir; en fazla N deneme yapılır.
5. **Sunum:** Sonuç tablosu, uygun ise otomatik grafik (zaman serisi → çizgi, kategori → sütun) ve kısa Türkçe özet.
6. **Değerlendirme:** 20 soruluk Türkçe test seti, execution accuracy.
""")
