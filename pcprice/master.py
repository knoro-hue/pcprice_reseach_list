"""モデルマスタ（VLOOKUP用）

取得した全モデルを data/master.json に蓄積し、終売後も消さずに残す。
output/model_master.xlsx を出力する（ドスパラは「モデルNo」= MC番号の数値を先頭列に置く）。
"""
from __future__ import annotations

import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# 蓄積する項目（products.json の列）
KEEP = ("maker", "id", "kind", "name", "brand", "price", "cpu", "gpu", "cpu_key", "gpu_key", "os", "mem", "mem_gb",
        "mem_type", "storage1", "storage_cap", "storage_gb", "cooler", "psu", "url")

# Excel の列（キー, 見出し, 幅）
COLS = [
    ("no", "モデルNo", 10), ("name", "製品名", 60), ("brand", "ブランド", 13), ("kind", "区分", 11),
    ("cpu_key", "CPU", 22), ("gpu_key", "GPU", 22), ("mem_gb", "メモリ(GB)", 10), ("storage_gb", "ストレージ(GB)", 13),
    ("cpu", "CPU（詳細）", 30), ("gpu", "グラフィックス（詳細）", 32), ("mem", "メモリ（詳細）", 20),
    ("mem_type", "メモリ規格", 14), ("storage1", "ストレージ（詳細）", 26), ("cooler", "クーラー", 24),
    ("psu", "電源", 28), ("os", "OS", 18), ("price", "最終価格(税込)", 13), ("state", "販売状況", 10),
    ("first", "初回確認日", 12), ("last", "最終確認日", 12), ("url", "商品URL", 45),
]


def ds_no(pid: str):
    """ドスパラの商品ID（MC12345）→ 12345（数値）"""
    m = re.fullmatch(r"MC(\d+)", pid or "")
    return int(m.group(1)) if m else None


def brand(r: dict) -> str:
    b = re.sub(r"^\d+\.", "", (r.get("brand") or "").strip())
    if b:
        return b
    n = r.get("name") or ""
    for k in ("GALLERIA", "THIRDWAVE", "raytrek", "G TUNE", "NEXTGEAR", "DAIV", "MousePro"):
        if n.upper().startswith(k.upper()):
            return k
    return n.split(" ")[0] if r.get("maker") == "ドスパラ" else ""


def update(master: dict, rows: list, today: str) -> dict:
    """{ "maker|id": {..., first, last} } を今日の取得結果で更新（無い商品は残す）"""
    for r in rows:
        if not r.get("id"):
            continue
        k = f"{r['maker']}|{r['id']}"
        m = master.get(k, {"first": today})
        m.update({f: r.get(f) for f in KEEP if r.get(f) not in (None, "")})
        m["last"] = max(m.get("last") or today, today)
        m["first"] = min(m.get("first") or today, today)
        master[k] = m
    return master


def _sheet(ws, rows, cols, today):
    ws.append([h for _, h, _ in cols])
    for r in rows:
        v = dict(r)
        v["brand"] = brand(r)
        v["state"] = "販売中" if r.get("last") == today else "終売・掲載終了"
        ws.append([v.get(k) for k, _, _ in cols])
    for i, (k, _, w) in enumerate(cols, start=1):
        c = ws.cell(row=1, column=i)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
        c.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = w
        if k == "price":
            for (x,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                x.number_format = "#,##0"
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"


def write_xlsx(path: str, master: dict, today: str):
    rows = list(master.values())
    ds = [dict(r, no=ds_no(r["id"])) for r in rows if r["maker"] == "ドスパラ" and ds_no(r["id"])]
    ds.sort(key=lambda r: r["no"])
    other = [dict(r, no=r["id"]) for r in rows if r["maker"] != "ドスパラ"]
    other.sort(key=lambda r: (r["maker"], str(r["id"])))

    wb = Workbook()
    ws = wb.active
    ws.title = "ドスパラ"
    _sheet(ws, ds, COLS, today)
    oc = [("maker", "メーカー", 12)] + [(k, "商品ID" if k == "no" else h, 22 if k == "no" else w) for k, h, w in COLS]
    _sheet(wb.create_sheet("競合（工房・マウス）"), other, oc, today)

    hp = wb.create_sheet("使い方")
    hp.column_dimensions["A"].width, hp.column_dimensions["B"].width = 18, 110
    for line in [
        ["更新日", today],
        ["件数", f"ドスパラ {len(ds)}件（販売中 {sum(r.get('last') == today for r in ds)}件） / 競合 {len(other)}件"],
        ["キー", "「ドスパラ」シートのA列「モデルNo」= ドスパラ商品ページURLの MC番号の数字（例 …/MC17958.html → 17958）"],
        ["VLOOKUP例", "=VLOOKUP($I2,[model_master.xlsx]ドスパラ!$A:$U,5,FALSE)  ← I列がモデルNoのとき。5=CPU, 6=GPU, 7=メモリ(GB), 8=ストレージ(GB)"],
        ["XLOOKUP例", "=XLOOKUP($I2,[model_master.xlsx]ドスパラ!$A:$A,[model_master.xlsx]ドスパラ!$E:$E,\"未登録\")"],
        ["文字列の番号", "モデルNoが文字列で入っている場合は VLOOKUP($I2*1, …) のように数値に変換してください"],
        ["終売モデル", "一度取得したモデルは終売後も残します（販売状況＝終売・掲載終了、最終確認日まで）"],
        ["注意", "BTOの基本構成（最低構成）のスペックです。カスタマイズ後の構成とは異なる場合があります"],
    ]:
        hp.append(line)
    for (c,) in hp.iter_rows(min_col=1, max_col=1):
        c.font = Font(bold=True)
    wb.save(path)
