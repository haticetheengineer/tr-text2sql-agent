"""Text-to-SQL agent: question -> SQL (LLM) -> read-only execution -> self-correction on error -> answer."""
from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd

MAX_ROWS = 500

SYSTEM = """Sen bir SQLite uzmanısın. Kullanıcının Türkçe sorusunu, verilen şemaya göre TEK bir SQLite SELECT sorgusuna çevir.
Kurallar:
- Sadece SELECT veya WITH ... SELECT yaz. INSERT/UPDATE/DELETE/DROP/ALTER/PRAGMA yasak.
- Şemada olmayan tablo veya sütun uydurma.
- Sütunlara anlamlı Türkçe takma adlar ver (örn. AS toplam_ciro).
- Para değerlerini ROUND(..., 2) ile yuvarla.
- Sonuç çok satırlıysa mantıklı bir ORDER BY ve gerekirse LIMIT ekle.
- Cevap olarak yalnızca ```sql ... ``` bloğu döndür, açıklama yazma."""


@dataclass
class Step:
    attempt: int
    sql: str
    error: str | None = None
    rows: int | None = None
    seconds: float = 0.0


@dataclass
class Result:
    question: str
    sql: str | None = None
    df: pd.DataFrame | None = None
    steps: list[Step] = field(default_factory=list)
    error: str | None = None
    explanation: str | None = None


# ----------------------------------------------------------------- safety
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b", re.I)


def _authorizer(action, *_):
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def validate(sql: str) -> str | None:
    s = sql.strip().rstrip(";")
    if ";" in s:
        return "Birden fazla ifade yasak."
    if not re.match(r"^\s*(with|select)\b", s, re.I):
        return "Sorgu SELECT veya WITH ile başlamalı."
    if _FORBIDDEN.search(re.sub(r"'[^']*'", "''", s)):
        return "Veriyi değiştiren komutlar yasak."
    return None


def run_sql(db: Path, sql: str) -> pd.DataFrame:
    """Read-only connection + authorizer: two independent layers against writes."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.set_authorizer(_authorizer)
    con.set_progress_handler(lambda: 1 if time.time() - t0 > 5 else 0, 10_000)  # 5 s timeout
    t0 = time.time()
    try:
        cur = con.execute(sql.strip().rstrip(";"))
        cols = [d[0] for d in cur.description]
        return pd.DataFrame(cur.fetchmany(MAX_ROWS), columns=cols)
    finally:
        con.close()


def extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


# ----------------------------------------------------------------- LLM
def gemini_llm(api_key: str, model: str = "gemini-2.5-flash") -> Callable[[str], str]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    def call(prompt: str) -> str:
        r = client.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0))
        return r.text or ""
    return call


def build_prompt(schema: str, question: str, history: list[Step]) -> str:
    p = f"ŞEMA:\n{schema}\n\nSORU: {question}\n"
    for s in history:
        p += f"\nÖnceki deneme {s.attempt}:\n```sql\n{s.sql}\n```\nHATA: {s.error}\nBu hatayı düzelterek sorguyu yeniden yaz.\n"
    return p


def ask(question: str, llm: Callable[[str], str], db: Path, schema: str, max_attempts: int = 3) -> Result:
    res = Result(question)
    failed: list[Step] = []
    for attempt in range(1, max_attempts + 1):
        t = time.time()
        sql = extract_sql(llm(build_prompt(schema, question, failed)))
        step = Step(attempt, sql)
        err = validate(sql)
        if err is None:
            try:
                df = run_sql(db, sql)
                step.rows, step.seconds = len(df), time.time() - t
                res.steps.append(step)
                res.sql, res.df = sql, df
                return res
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"
        step.error, step.seconds = err, time.time() - t
        res.steps.append(step)
        failed.append(step)
    res.error = res.steps[-1].error
    return res


def explain(llm_raw: Callable[[str], str], question: str, sql: str, df: pd.DataFrame) -> str:
    prompt = (f"Soru: {question}\nSQL: {sql}\nSonuç (ilk 20 satır):\n{df.head(20).to_string(index=False)}\n\n"
              "Bu sonucu Türkçe, 2-3 cümleyle, sayıları vererek özetle. SQL yazma, sonuçta olmayan bilgi ekleme.")
    return llm_raw(prompt)


def gemini_text(api_key: str, model: str = "gemini-2.5-flash") -> Callable[[str], str]:
    from google import genai
    client = genai.Client(api_key=api_key)
    return lambda p: client.models.generate_content(model=model, contents=p).text or ""


# ----------------------------------------------------------------- evaluation
def same_result(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    """Execution accuracy: same multiset of rows, ignoring column names and row order; floats rounded."""
    if a.shape != b.shape:
        return False
    def norm(df):
        rows = [tuple(None if (isinstance(v, float) and v != v) else (round(v, 1) if isinstance(v, float) else v) for v in r)
                for r in df.itertuples(index=False)]
        return sorted(rows, key=str)
    return norm(a) == norm(b)
