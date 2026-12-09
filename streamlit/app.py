"""Dashboard Penjualan Produk BKMT Kabupaten Kotabaru (Streamlit, interaktif).

Fitur interaktif:
  - filter multi-pilih (bulan, kategori, kecamatan, saluran, metode pembayaran) di sidebar
  - 10 grafik Plotly yang jenis, urutan, warna, dan judulnya sama dengan laporan (skrip powerbi/python_visuals)
  - hover tooltip, zoom, pan, simpan sebagai gambar, klik legenda
  - klik batang/bagian grafik untuk memfilter seluruh dashboard (cross-filter)
  - tab tabel data + unduh CSV

Jalankan dari folder repository:
    pip install -r streamlit/requirements.txt
    streamlit run streamlit/app.py

Versi statis lama (gambar PNG matplotlib) ada di streamlit/app_statis.py.
"""
import base64
import json
import re
import textwrap
import zlib
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "powerbi" / "BKMT_PowerBI_Data.xlsx"
PETA_SRC = ROOT / "powerbi" / "python_visuals" / "v04_peta_kecamatan.py"

BLUE, ORANGE, AQUA = "#2A78D6", "#EB6834", "#1BAF7A"
GRAY, GRAY_D = "#C9C8C2", "#8D8C86"
INK, INK2, GRID = "#111827", "#4B5563", "#E6E5E0"
PALET = [BLUE, ORANGE, AQUA, "#8D8C86", "#9B59B6", "#F2B134", "#D6336C"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

st.set_page_config(page_title="Dashboard Penjualan BKMT Kotabaru", layout="wide")
st.markdown("""
<style>
.block-container{padding-top:3rem;padding-bottom:1rem;max-width:1900px}
[data-testid="stMetric"]{background:#fff;border:1px solid #E1E6EE;border-radius:8px;padding:10px 14px}
[data-testid="stMetricValue"]{font-size:1.6rem}
h1{font-size:1.65rem !important;margin-bottom:0 !important}
/* Paksa tema terang apa pun pengaturan tema/mode gelap di browser atau Streamlit Cloud */
.stApp,[data-testid="stAppViewContainer"],[data-testid="stHeader"]{background:#EEF3FA !important;color:#111827 !important}
[data-testid="stSidebar"],[data-testid="stSidebar"] > div{background:#FFFFFF !important}
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label,.stApp span,.stApp li,[data-testid="stCaptionContainer"]{color:#111827}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] *{color:#4B5563 !important}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] *{color:#111827 !important}
[data-baseweb="select"] > div,[data-baseweb="select"] input{background:#fff !important;color:#111827 !important}
[data-baseweb="popover"] *,[data-baseweb="menu"] *{background:#fff;color:#111827}
button[data-baseweb="tab"]{color:#111827 !important}
.stButton button,.stDownloadButton button{background:#fff !important;color:#111827 !important;border:1px solid #C9D3E3 !important}
.insight{background:#FFFFFF;border:1px solid #E1E6EE;border-left:4px solid #2A78D6;border-radius:6px;padding:8px 12px;margin:-4px 0 14px 0;font-size:0.86rem;line-height:1.45;color:#111827}
.insight b{color:#111827}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ format
def rp(v):
    return "Rp" + format(int(round(v)), ",").replace(",", ".")


def jt(v, d=1):
    return ("Rp%.*f jt" % (d, v / 1e6)).replace(".", ",")


def ribuan(v):
    return format(int(round(v)), ",").replace(",", ".")


def pct(v, d=1):
    return ("%.*f%%" % (d, v * 100)).replace(".", ",")


# ------------------------------------------------------------------ data
@st.cache_data
def muat():
    x = pd.ExcelFile(DATA)
    return x.parse("Penjualan"), x.parse("Kecamatan"), x.parse("Kalender")


@st.cache_data
def muat_peta():
    """Batas kecamatan (GADM) yang tertanam di skrip visual 4 Power BI."""
    teks = PETA_SRC.read_text(encoding="utf-8")
    baris = re.search(r"^PETA = .*$", teks, re.M).group(0)
    ns = {"zlib": zlib, "base64": base64, "json": json}
    exec(baris, ns)
    return ns["PETA"]


P, K, C = muat()
PETA = muat_peta()
BULAN = list(C.drop_duplicates("Bulan").sort_values("Bulan Urut")["Bulan"])
PARSIAL = set(C.loc[C["Bulan Parsial"], "Bulan"])
KATEGORI = ["Setelan", "Kain", "Selendang", "Tas", "Bros"]
KECAMATAN = list(K["Kecamatan"])
SALURAN = sorted(P["Saluran Penjualan"].unique())
METODE = sorted(P["Metode Pembayaran"].unique())
NAMA_PETA = dict(zip(K["Kecamatan"], K["Nama Peta"]))

# ------------------------------------------------------------------ filter (sidebar + klik grafik)
FILTER_KEYS = ("f_bulan", "f_kat", "f_kec", "f_sal", "f_met")
for k in FILTER_KEYS:
    st.session_state.setdefault(k, [])
st.session_state.setdefault("ver", 0)   # naik tiap klik/reset supaya pilihan grafik ikut dibersihkan

# Klik pada grafik disimpan dulu di "_pending", lalu diterapkan di sini sebelum widget sidebar dibuat
# (Streamlit tidak mengizinkan mengubah nilai widget setelah widget itu dibuat).
if "_pending" in st.session_state:
    _k, _v = st.session_state.pop("_pending")
    if _v not in st.session_state[_k]:
        st.session_state[_k] = st.session_state[_k] + [_v]


def reset_filter():
    for k in FILTER_KEYS:
        st.session_state[k] = []
    st.session_state["ver"] += 1


with st.sidebar:
    st.header("Filter")
    st.caption("Kosongkan pilihan = tampilkan semua. Klik batang/irisan pada grafik juga ikut memfilter.")
    f_bulan = st.multiselect("Bulan", BULAN, key="f_bulan")
    f_kat = st.multiselect("Kategori Produk", KATEGORI, key="f_kat")
    f_kec = st.multiselect("Kecamatan", KECAMATAN, key="f_kec")
    f_sal = st.multiselect("Saluran Penjualan", SALURAN, key="f_sal")
    f_met = st.multiselect("Metode Pembayaran", METODE, key="f_met")
    st.button("Reset semua filter", width="stretch", on_click=reset_filter)

p = P.merge(C, on="Tanggal", how="left")
if f_bulan:
    p = p[p["Bulan"].isin(f_bulan)]
if f_kat:
    p = p[p["Kategori Produk"].isin(f_kat)]
if f_kec:
    p = p[p["Kecamatan"].isin(f_kec)]
if f_sal:
    p = p[p["Saluran Penjualan"].isin(f_sal)]
if f_met:
    p = p[p["Metode Pembayaran"].isin(f_met)]
kal = C[C["Bulan"].isin(f_bulan)] if f_bulan else C

# ------------------------------------------------------------------ kepala + KPI
st.title("Dashboard Penjualan Produk BKMT Kabupaten Kotabaru")
st.caption("Jun 2025 – Jun 2026 · %s dari %s transaksi sesuai filter · arahkan kursor ke grafik untuk detail, "
           "klik untuk memfilter" % (ribuan(len(p)), ribuan(len(P))))

total, trx, unit = p["Total"].sum(), len(p), p["Jumlah"].sum()
setelan = p.loc[p["Kategori Produk"] == "Setelan", "Total"].sum()
m = st.columns(5)
m[0].metric("Total Penjualan", jt(total))
m[1].metric("Jumlah Transaksi", ribuan(trx))
m[2].metric("Unit Terjual", ribuan(unit))
m[3].metric("Rata-rata per Transaksi", rp(total / trx) if trx else "–")
m[4].metric("Porsi Setelan", pct(setelan / total) if total else "–")

if trx == 0:
    st.warning("Tidak ada transaksi untuk kombinasi filter ini. Ubah atau reset filter di sidebar.")
    st.stop()


# ------------------------------------------------------------------ helper grafik
TINGGI = 430          # tinggi standar tiap grafik (px)
TINGGI_B3 = 480       # baris 3 (peta, heatmap, donat, 100%) sedikit lebih tinggi
JUDUL_LEBAR = 58      # batas karakter per baris judul (kolom 1/3 lebar)
JUDUL_SEMPIT = 42     # batas karakter per baris judul (kolom 1/4 lebar)


def rb(v):
    return "Rp" + ribuan(v / 1e3) + " rb"


def rapikan(fig, judul, tinggi=TINGGI, legend=True, lebar=JUDUL_LEBAR):
    """Gaya bersama: judul berupa kalimat temuan (rata kiri, dibungkus otomatis), latar putih, grid tipis."""
    baris = textwrap.wrap(judul, lebar) or [judul]
    fig.update_layout(
        title=dict(text="<b>%s</b>" % "<br>".join(baris), x=0.0, xanchor="left", xref="paper",
                   y=1, yref="container", yanchor="top", pad=dict(t=12),
                   font=dict(size=14, color=INK)),
        height=tinggi, margin=dict(l=10, r=10, t=44 + 20 * len(baris), b=40), template="plotly_white",
        font=dict(color=INK), showlegend=legend, hoverlabel=dict(bgcolor="white", font=dict(color=INK)),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", y=-0.18, x=0, font=dict(color=INK)),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def sumbu_jt(fig, batas, sumbu="y"):
    """Sumbu nilai mulai dari nol dengan label 'RpX jt' (seperti grafik di laporan)."""
    langkah = next(s for s in (1e6, 2e6, 5e6, 10e6, 25e6, 50e6, 100e6, 250e6) if batas / s <= 8) if batas > 0 else 1e6
    nilai = [i * langkah for i in range(int(batas // langkah) + 1)]
    upd = dict(range=[0, max(batas, 1)], tickvals=nilai, ticktext=["Rp%d jt" % round(v / 1e6) for v in nilai])
    (fig.update_yaxes if sumbu == "y" else fig.update_xaxes)(**upd)


def sumbu_rb(fig, batas):
    langkah = next(s for s in (50e3, 100e3, 200e3, 500e3, 1e6) if batas / s <= 6) if batas > 0 else 100e3
    nilai = [i * langkah for i in range(int(batas // langkah) + 1)]
    fig.update_yaxes(range=[0, max(batas, 1)], tickvals=nilai, ticktext=["Rp%d rb" % round(v / 1e3) for v in nilai])


def catatan_bawah(fig, teks, ruang=30):
    """Catatan kecil di pojok kiri bawah grafik (pengganti fig.text pada versi matplotlib).
    ruang = tinggi (px) yang disisakan untuk label sumbu-x di atas catatan."""
    baris = textwrap.wrap(teks, 90)
    b = ruang + 14 * len(baris) + 6
    fig.update_layout(margin=dict(b=b))
    fig.add_annotation(text="<br>".join(baris), xref="paper", yref="paper", x=0, y=0, xanchor="left", yanchor="bottom",
                       yshift=-(b - 4), showarrow=False, font=dict(size=9.5, color=INK2), align="left")


def minta_filter(kolom_state, nilai):
    """Antrekan nilai ke filter sidebar, lalu jalankan ulang halaman."""
    if nilai is None:
        return
    if isinstance(nilai, (list, tuple)):
        nilai = nilai[0]
    if nilai in st.session_state[kolom_state]:
        return
    st.session_state["_pending"] = (kolom_state, nilai)
    st.session_state["ver"] += 1
    st.rerun()


def klik(fig, key, kolom_state, nilai_dari="y"):
    """Tampilkan grafik; bila batang/irisan diklik, nilainya ditambahkan ke filter di sidebar."""
    ev = st.plotly_chart(fig, key="%s_%d" % (key, st.session_state["ver"]), on_select="rerun",
                         selection_mode="points", width="stretch", config={"displaylogo": False}, theme=None)
    pts = ev.selection.points if ev and ev.selection else []
    if pts:
        pt = pts[0]
        minta_filter(kolom_state, pt.get(nilai_dari) if nilai_dari in pt else pt.get("label", pt.get("customdata")))


def insight(teks):
    """Kotak insight di bawah grafik; teks dihitung ulang mengikuti filter."""
    st.markdown('<div class="insight"><b>Insight.</b> %s</div>' % teks, unsafe_allow_html=True)


def grup(df, by, **agg):
    return df.groupby(by, as_index=False).agg(**agg)


# ------------------------------------------------------------------ 10 grafik, disusun sama seperti dashboard Power BI dan laporan:
#   baris 1 (waktu)  : Visual 1, 6, 10
#   baris 2 (produk) : Visual 2, 3, 7
#   baris 3 (wilayah, saluran) : Visual 4, 9, 5, 8
# Jenis grafik, warna, urutan, dan judul mengikuti skrip powerbi/python_visuals/v01..v10 (gambar di laporan).
tab_dash, tab_data = st.tabs(["Dashboard", "Data transaksi"])
with tab_dash:
    st.markdown("##### Kapan penjualan tinggi dan rendah?")
    c1, c2, c3 = st.columns(3)

    # Visual 1 · Grafik garis: tren penjualan bulanan
    with c1:
        d = grup(p, ["Bulan", "Bulan Urut"], T=("Total", "sum")).sort_values("Bulan Urut")
        d["parsial"] = d["Bulan"].isin(PARSIAL)
        fig = go.Figure(go.Scatter(
            x=d["Bulan"], y=d["T"], mode="lines+markers+text", line=dict(color=BLUE, width=2.5),
            marker=dict(size=9, color=["white" if x else BLUE for x in d["parsial"]], line=dict(color=BLUE, width=2)),
            text=[jt(v) for v in d["T"]], textposition="top center", textfont=dict(size=9),
            customdata=[[jt(v), "bulan parsial" if x else "bulan penuh"] for v, x in zip(d["T"], d["parsial"])],
            hovertemplate="<b>%{x}</b><br>Penjualan: %{customdata[0]}<br>%{customdata[1]}<extra></extra>"))
        pen = d[~d["parsial"]]
        jdl = "1 · Tren penjualan bulanan"
        if len(pen) >= 1:
            hi, lo = pen.loc[pen["T"].idxmax()], pen.loc[pen["T"].idxmin()]
            jdl = "1 · Tren bulanan: tertinggi %s (%s), terendah %s (%s)" % (hi["Bulan"], jt(hi["T"]), lo["Bulan"], jt(lo["T"]))
        rapikan(fig, jdl, legend=False)
        sumbu_jt(fig, d["T"].max() * 1.18)
        fig.update_xaxes(categoryorder="array", categoryarray=list(d["Bulan"]), tickangle=-45, showgrid=False)
        catatan_bawah(fig, "○ = bulan parsial (data belum sebulan penuh), tidak dihitung sebagai tertinggi/terendah.", ruang=62)
        klik(fig, "g1", "f_bulan", "x")
        if len(pen) >= 2:
            insight("Penjualan bulan penuh berkisar %s (%s) sampai %s (%s), dengan rata-rata %s per bulan. "
                    "Titik berongga menandai bulan parsial." % (jt(lo["T"]), lo["Bulan"], jt(hi["T"]), hi["Bulan"], jt(pen["T"].mean())))
        else:
            insight("Total penjualan pada pilihan ini %s. Pilih lebih dari satu bulan penuh untuk melihat arah tren." % jt(d["T"].sum()))

    # Visual 6 · Grafik garis dua seri: transfer dan tunai per bulan
    with c2:
        d = grup(p, ["Bulan", "Bulan Urut", "Metode Pembayaran"], T=("Total", "sum"))
        pv = d.pivot_table(index=["Bulan Urut", "Bulan"], columns="Metode Pembayaran", values="T",
                           aggfunc="sum", fill_value=0).sort_index(level=0)
        bln = list(pv.index.get_level_values(1))
        fig = go.Figure()
        for mtd in [m for m in ("Transfer", "Tunai") if m in pv.columns] + [m for m in pv.columns if m not in ("Transfer", "Tunai")]:
            c = {"Transfer": BLUE, "Tunai": ORANGE}.get(mtd, GRAY_D)
            fig.add_trace(go.Scatter(
                x=bln, y=pv[mtd].values, mode="lines+markers", name=mtd, line=dict(color=c, width=2.5),
                marker=dict(size=8, color=["white" if b in PARSIAL else c for b in bln], line=dict(color=c, width=2)),
                customdata=[mtd] * len(bln),
                hovertemplate="<b>%{x}</b><br>" + mtd + ": Rp%{y:,.0f}<extra></extra>"))
        rapikan(fig, "6 · Transfer dan tunai per bulan")
        sumbu_jt(fig, pv.values.max() * 1.15)
        fig.update_xaxes(categoryorder="array", categoryarray=bln, tickangle=-45, showgrid=False)
        fig.update_layout(legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", bgcolor="rgba(0,0,0,0)"))
        catatan_bawah(fig, "○ = bulan parsial (data belum sebulan penuh).", ruang=62)
        klik(fig, "g6", "f_met", "customdata")
        mt = d.groupby("Metode Pembayaran")["T"].sum()
        teks = "Transfer %s dan tunai %s dari total nilai penjualan." % (
            pct(mt.get("Transfer", 0) / mt.sum()), pct(mt.get("Tunai", 0) / mt.sum()))
        if {"Transfer", "Tunai"} <= set(pv.columns) and len(pv) > 1:
            bt = pv["Tunai"].idxmax()
            teks += " Penjualan tunai tertinggi pada %s (%s, dibanding transfer %s)." % (
                bt[1], jt(pv.loc[bt, "Tunai"]), jt(pv.loc[bt, "Transfer"]))
        insight(teks)

    # Visual 10 · Batang vertikal: rata-rata penjualan per hari dalam seminggu
    with c3:
        h = grup(p, ["Hari", "Hari Urut"], T=("Total", "sum"))
        h = pd.DataFrame({"Hari": HARI}).merge(h[["Hari", "T"]], on="Hari", how="left").fillna({"T": 0})
        h["N"] = h["Hari"].map(kal.groupby("Hari").size()).fillna(0)
        h = h[h["N"] > 0].reset_index(drop=True)
        h["Rata"] = h["T"] / h["N"]
        i_lo, i_hi = int(h["Rata"].idxmin()), int(h["Rata"].idxmax())
        fig = go.Figure(go.Bar(
            x=h["Hari"], y=h["Rata"], marker_color=[ORANGE if i == i_lo else GRAY for i in range(len(h))],
            text=["%d" % round(v / 1e3) for v in h["Rata"]], textposition="outside",
            customdata=h[["N"]], hovertemplate="<b>%{x}</b><br>Rata-rata per hari: Rp%{y:,.0f}<br>(%{customdata[0]} hari kalender)<extra></extra>"))
        lo, hi = h.loc[i_lo], h.loc[i_hi]
        rapikan(fig, "10 · Terendah %s (%s/hari), tertinggi %s (%s/hari)" % (lo["Hari"], rb(lo["Rata"]), hi["Hari"], rb(hi["Rata"])), legend=False)
        sumbu_rb(fig, h["Rata"].max() * 1.15)
        fig.update_xaxes(categoryorder="array", categoryarray=HARI, showgrid=False)
        catatan_bawah(fig, "Rata-rata penjualan per hari kalender; hari tanpa transaksi ikut dihitung. Label = Rp ribu.")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, theme=None)
        rata_harian = h["T"].sum() / h["N"].sum()
        insight("<b>%s</b> tertinggi (%s per hari), <b>%s</b> terendah (%s), %s di bawah %s dan %s di bawah rata-rata harian (%s)." % (
            hi["Hari"], rb(hi["Rata"]), lo["Hari"], rb(lo["Rata"]), pct(1 - lo["Rata"] / hi["Rata"], 0), hi["Hari"],
            pct(1 - lo["Rata"] / rata_harian, 0), rb(rata_harian)))

    st.markdown("##### Produk apa yang menopang pendapatan?")
    c1, c2, c3 = st.columns(3)

    # Visual 2 · Batang horizontal: penjualan per kategori produk
    with c1:
        d = grup(p, "Kategori Produk", T=("Total", "sum")).sort_values("T").reset_index(drop=True)
        tot_k = d["T"].sum()
        fig = go.Figure(go.Bar(
            x=d["T"], y=d["Kategori Produk"], orientation="h",
            marker_color=[BLUE if i == len(d) - 1 else GRAY for i in range(len(d))],
            text=["%s  (%s)" % (jt(v), pct(v / tot_k)) for v in d["T"]], textposition="outside",
            hovertemplate="<b>%{y}</b><br>Penjualan: Rp%{x:,.0f}<extra></extra>"))
        t1 = d.iloc[-1]
        rapikan(fig, "2 · %s menyumbang %s penjualan" % (t1["Kategori Produk"], pct(t1["T"] / tot_k)), legend=False)
        sumbu_jt(fig, d["T"].max() * 1.45, sumbu="x")
        fig.update_yaxes(showgrid=False)
        klik(fig, "g2", "f_kat", "y")
        if len(d) > 1:
            insight("<b>%s</b> menyumbang %s atau %s penjualan. Kategori lain jika digabung hanya %s." % (
                t1["Kategori Produk"], jt(t1["T"]), pct(t1["T"] / tot_k), pct(1 - t1["T"] / tot_k)))
        else:
            insight("Hanya kategori <b>%s</b> pada pilihan ini, total %s." % (t1["Kategori Produk"], jt(t1["T"])))

    # Visual 3 · Batang vertikal: penjualan per jenis produk
    with c2:
        d = grup(p, "Jenis Produk", T=("Total", "sum")).sort_values("T", ascending=False).reset_index(drop=True)
        SINGKAT = {"Setelan 3 in 1 (Baju, Rok, Selendang)": "Setelan<br>3 in 1"}
        nama = [SINGKAT.get(n, "<br>".join(textwrap.wrap(n, 10))) for n in d["Jenis Produk"]]
        fig = go.Figure(go.Bar(
            x=nama, y=d["T"], marker_color=[BLUE if i == 0 else GRAY for i in range(len(d))],
            text=[("%.1f" % (v / 1e6)).replace(".", ",") for v in d["T"]], textposition="outside",
            customdata=d[["Jenis Produk"]], hovertemplate="<b>%{customdata[0]}</b><br>Penjualan: Rp%{y:,.0f}<extra></extra>"))
        if len(d) >= 2:
            jdl = "3 · %s = %s× jenis produk terlaris kedua" % (
                d.loc[0, "Jenis Produk"].split(" (")[0], ("%.1f" % (d.loc[0, "T"] / d.loc[1, "T"])).replace(".", ","))
        else:
            jdl = "3 · Penjualan per jenis produk"
        rapikan(fig, jdl, legend=False)
        sumbu_jt(fig, d["T"].max() * 1.15)
        fig.update_xaxes(showgrid=False, tickfont=dict(size=10))
        catatan_bawah(fig, "Label = Rp juta.", ruang=40)
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, theme=None)
        j1, j0 = d.iloc[0], d.iloc[-1]
        if len(d) >= 2:
            insight("<b>%s</b> menghasilkan %s kali penjualan jenis kedua, %s (%s). Jenis terkecil <b>%s</b> (%s)." % (
                j1["Jenis Produk"].split(" (")[0], ("%.1f" % (j1["T"] / d.loc[1, "T"])).replace(".", ","),
                d.loc[1, "Jenis Produk"], jt(d.loc[1, "T"]), j0["Jenis Produk"], jt(j0["T"])))
        else:
            insight("Hanya jenis <b>%s</b> pada pilihan ini, total %s." % (j1["Jenis Produk"], jt(j1["T"])))

    # Visual 7 · Batang berkelompok: porsi unit vs porsi nilai per kategori
    with c3:
        d = grup(p, "Kategori Produk", U=("Jumlah", "sum"), T=("Total", "sum"), N=("ID Transaksi", "count"))
        d["Porsi Unit"] = d["U"] / d["U"].sum()
        d["Porsi Nilai"] = d["T"] / d["T"].sum()
        d["Kategori Produk"] = pd.Categorical(d["Kategori Produk"], KATEGORI, ordered=True)
        d = d.sort_values("Kategori Produk").reset_index(drop=True)
        d["Kategori Produk"] = d["Kategori Produk"].astype(str)
        fig = go.Figure()
        fig.add_bar(name="Porsi unit", x=d["Kategori Produk"], y=d["Porsi Unit"], marker_color=GRAY_D,
                    text=[pct(v) for v in d["Porsi Unit"]], textposition="outside",
                    customdata=d[["U"]], hovertemplate="<b>%{x}</b><br>Porsi unit: %{y:.1%} (%{customdata[0]} unit)<extra></extra>")
        fig.add_bar(name="Porsi nilai penjualan", x=d["Kategori Produk"], y=d["Porsi Nilai"], marker_color=BLUE,
                    text=[pct(v) for v in d["Porsi Nilai"]], textposition="outside",
                    customdata=d[["T"]], hovertemplate="<b>%{x}</b><br>Porsi nilai: %{y:.1%} (Rp%{customdata[0]:,.0f})<extra></extra>")
        rapikan(fig, "7 · Porsi unit vs porsi nilai penjualan per kategori")
        fig.update_layout(barmode="group", bargap=0.25, legend=dict(orientation="h", x=1, xanchor="right", y=1.0, yanchor="bottom"))
        fig.update_traces(textfont=dict(size=10))
        fig.update_yaxes(tickformat=".0%", range=[0, max(d["Porsi Unit"].max(), d["Porsi Nilai"].max()) * 1.2])
        fig.update_xaxes(showgrid=False)
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, theme=None)
        d["selisih"] = d["Porsi Nilai"] - d["Porsi Unit"]
        up, dn = d.loc[d["selisih"].idxmax()], d.loc[d["selisih"].idxmin()]
        dn_rata = dn["U"] / dn["N"] if dn["N"] else 0
        insight("<b>%s</b> menyumbang %s unit tetapi hanya %s nilai penjualan, sedangkan <b>%s</b> menyumbang %s unit dan %s nilai. "
                "%s dibeli rata-rata %s unit per transaksi." % (
                    dn["Kategori Produk"], pct(dn["Porsi Unit"]), pct(dn["Porsi Nilai"]),
                    up["Kategori Produk"], pct(up["Porsi Unit"]), pct(up["Porsi Nilai"]),
                    dn["Kategori Produk"], ("%.1f" % dn_rata).replace(".", ",")))

    st.markdown("##### Di mana dan lewat jalur apa penjualan terjadi?")
    c1, c2, c3, c4 = st.columns(4)

    # Visual 4 · Peta koroplet: penjualan per kecamatan
    with c1:
        pk = grup(p, "Kecamatan", T=("Total", "sum")).merge(K[["Kecamatan", "Nama Peta", "Penduduk 2024"]], on="Kecamatan")
        pk = pk[pk["T"] > 0]
        pk["Per Jiwa"] = pk["T"] / pk["Penduduk 2024"]
        per_peta = pk.groupby("Nama Peta")["T"].sum()
        vmax = max(per_peta.max(), 1)
        tot_kec = pk["T"].sum()
        skala = [[0, "#CDE2FB"], [0.333, "#6DA7EC"], [0.667, "#2A78D6"], [1, "#104281"]]

        def warna_peta(nama):
            return px.colors.sample_colorscale(skala, [per_peta[nama] / vmax])[0] if nama in per_peta.index else "#F1F0EC"

        fig = go.Figure()
        for nama, cincin in PETA.items():
            if nama in per_peta.index:
                baris = pk[pk["Nama Peta"] == nama]
                tip = "<br>".join("%s: %s (%s)" % (r["Kecamatan"], jt(r["T"]), pct(r["T"] / tot_kec)) for _, r in baris.iterrows())
                hover = "<b>%s</b><br>%s<extra></extra>" % (nama, tip)
            else:
                hover = "<b>%s</b><br>belum ada transaksi<extra></extra>" % nama
            for r in cincin:
                fig.add_trace(go.Scatter(x=[q[0] for q in r], y=[q[1] for q in r], mode="lines", fill="toself",
                                         fillcolor=warna_peta(nama), line=dict(color="white", width=0.6),
                                         hoveron="fills", hovertemplate=hover, showlegend=False))
        urut = pk.sort_values("T", ascending=False).reset_index(drop=True)
        rapikan(fig, "4 · %s terbesar: %s penjualan" % (urut.loc[0, "Kecamatan"], pct(urut.loc[0, "T"] / tot_kec)),
                tinggi=TINGGI_B3, legend=False, lebar=JUDUL_SEMPIT)
        fig.update_xaxes(visible=False, range=[115.45, 116.62], domain=[0, 0.42], scaleanchor="y", scaleratio=1)
        fig.update_yaxes(visible=False, range=[-4.80, -2.25])
        # Daftar kecamatan di samping peta (sama seperti visual 4 di laporan)
        shapes, notes = [], []
        for i, r in urut.iterrows():
            yy = 0.95 - i * 0.135
            shapes.append(dict(type="rect", xref="paper", yref="paper", x0=0.46, x1=0.50, y0=yy - 0.03, y1=yy + 0.03,
                               fillcolor=warna_peta(r["Nama Peta"]), line=dict(width=0)))
            notes.append(dict(xref="paper", yref="paper", x=0.53, y=yy + 0.026, xanchor="left", showarrow=False,
                              text=("<b>%s</b>" if i == 0 else "%s") % r["Kecamatan"], font=dict(size=10, color=INK)))
            notes.append(dict(xref="paper", yref="paper", x=0.53, y=yy - 0.03, xanchor="left", showarrow=False,
                              text="%s (%s) · Rp%s/jiwa" % (jt(r["T"]), pct(r["T"] / tot_kec), ribuan(r["Per Jiwa"])),
                              font=dict(size=8.5, color=INK2)))
        fig.update_layout(shapes=shapes, annotations=list(fig.layout.annotations) + notes)
        catatan_bawah(fig, "Warna = total penjualan. Abu-abu = belum ada transaksi. P. Laut Sigam belum terpisah di peta GADM, "
                           "warnanya digabung dengan P. Laut Utara.")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, theme=None)
        insight("<b>%s</b> terbesar (%s; %s)%s. Terkecil <b>%s</b> (%s)." % (
            urut.loc[0, "Kecamatan"], jt(urut.loc[0, "T"]), pct(urut.loc[0, "T"] / tot_kec),
            (", diikuti %s" % " dan ".join("%s (%s)" % (r["Kecamatan"], jt(r["T"])) for _, r in urut.iloc[1:3].iterrows())) if len(urut) > 1 else "",
            urut.iloc[-1]["Kecamatan"], jt(urut.iloc[-1]["T"])))

    # Visual 9 · Peta panas: komposisi kategori di tiap kecamatan (tiap baris = 100%)
    with c2:
        pv = p.pivot_table(index="Kecamatan", columns="Kategori Produk", values="Total", aggfunc="sum", fill_value=0)
        pv = pv.reindex(columns=[k for k in KATEGORI if k in pv.columns])
        pv = pv.loc[pv.sum(axis=1).sort_values(ascending=False).index]
        pr = pv.div(pv.sum(axis=1), axis=0)
        fig = go.Figure(go.Heatmap(
            z=pr.values, x=list(pr.columns), y=list(pr.index), zmin=0, zmax=0.8, showscale=False, xgap=2, ygap=2,
            colorscale=[[0, "#F4F8FE"], [0.5, "#86B6EF"], [1, "#1C5CAB"]],
            text=[["%d" % round(v * 100) for v in row] for row in pr.values], texttemplate="%{text}", textfont=dict(size=11),
            customdata=pv.values, hovertemplate="<b>%{y}</b> · %{x}<br>%{z:.1%} dari penjualan kecamatan<br>Rp%{customdata:,.0f}<extra></extra>"))
        rapikan(fig, "9 · Komposisi kategori di tiap kecamatan (tiap baris = 100%)", tinggi=TINGGI_B3, legend=False, lebar=JUDUL_SEMPIT)
        fig.update_yaxes(autorange="reversed", showgrid=False, ticks="")
        fig.update_xaxes(showgrid=False, side="bottom", ticks="")
        catatan_bawah(fig, "Angka = % nilai penjualan di dalam tiap kecamatan.")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False}, theme=None)
        if "Setelan" in pr.columns and len(pr):
            s = pr["Setelan"]
            teks = "Setelan menjadi kategori terbesar di %s dari %s kecamatan dengan porsi %d–%d%%; tertinggi di %s (%d%%)." % (
                int((pr.idxmax(axis=1) == "Setelan").sum()), len(pr), round(s.min() * 100), round(s.max() * 100), s.idxmax(), round(s.max() * 100))
            if "Bros" in pr.columns and len(pr) > 1:
                teks += " Bros paling menonjol di %s (%d%%)." % (pr["Bros"].idxmax(), round(pr["Bros"].max() * 100))
        else:
            kc, kt = pr.stack().idxmax()
            teks = "Porsi terbesar: <b>%s</b> di <b>%s</b> (%s)." % (kt, kc, pct(pr.loc[kc, kt]))
        insight(teks)

    # Visual 5 · Diagram donat: porsi penjualan per saluran
    with c3:
        d = grup(p, "Saluran Penjualan", T=("Total", "sum")).sort_values("T", ascending=False).reset_index(drop=True)
        tot_s = d["T"].sum()
        WARNA_SAL = {"WhatsApp": AQUA, "Via Pengurus BKMT": GRAY_D, "Langsung": GRAY}
        cols = [WARNA_SAL.get(n, BLUE) for n in d["Saluran Penjualan"]]
        fig = go.Figure(go.Pie(
            labels=d["Saluran Penjualan"], values=d["T"], hole=0.62, sort=False, direction="clockwise", rotation=0,
            marker=dict(colors=cols, line=dict(color="white", width=2)), textinfo="none", domain=dict(x=[0, 0.5], y=[0.05, 0.95]),
            hovertemplate="<b>%{label}</b><br>Rp%{value:,.0f} (%{percent})<extra></extra>"))
        rapikan(fig, "5 · %s saluran terbesar: %s penjualan" % (d.loc[0, "Saluran Penjualan"], pct(d.loc[0, "T"] / tot_s)),
                tinggi=TINGGI_B3, legend=False, lebar=JUDUL_SEMPIT)
        shapes = []
        notes = [dict(x=0.25, y=0.5, xref="paper", yref="paper", showarrow=False, xanchor="center",
                      text="<b>%s</b><br><span style='font-size:10px;color:%s'>total</span>" % (jt(tot_s), INK2), font=dict(size=13, color=INK))]
        for i, r in d.iterrows():
            yy = 0.72 - i * 0.24
            shapes.append(dict(type="rect", xref="paper", yref="paper", x0=0.56, x1=0.60, y0=yy - 0.035, y1=yy + 0.035,
                               fillcolor=cols[i], line=dict(width=0)))
            notes.append(dict(xref="paper", yref="paper", x=0.63, y=yy + 0.03, xanchor="left", showarrow=False,
                              text=("<b>%s</b>" if i == 0 else "%s") % r["Saluran Penjualan"], font=dict(size=11, color=INK)))
            notes.append(dict(xref="paper", yref="paper", x=0.63, y=yy - 0.035, xanchor="left", showarrow=False,
                              text="%s · %s" % (pct(r["T"] / tot_s), jt(r["T"])), font=dict(size=10, color=INK2)))
        fig.update_layout(shapes=shapes, annotations=list(fig.layout.annotations) + notes)
        klik(fig, "g5", "f_sal", "label")
        insight("<b>%s</b> menjadi saluran terbesar dengan %s (%s)%s." % (
            d.loc[0, "Saluran Penjualan"], jt(d.loc[0, "T"]), pct(d.loc[0, "T"] / tot_s),
            (", diikuti " + " dan ".join("%s (%s)" % (r["Saluran Penjualan"], pct(r["T"] / tot_s)) for _, r in d.iloc[1:].iterrows())) if len(d) > 1 else ""))

    # Visual 8 · Batang bertumpuk 100%: metode pembayaran di setiap saluran
    with c4:
        URUT_SAL = ["WhatsApp", "Via Pengurus BKMT", "Langsung"]
        pv = p.pivot_table(index="Saluran Penjualan", columns="Metode Pembayaran", values="ID Transaksi", aggfunc="count", fill_value=0)
        pv = pv.reindex([s for s in URUT_SAL if s in pv.index] + [s for s in pv.index if s not in URUT_SAL])
        pr = pv.div(pv.sum(axis=1), axis=0)
        fig = go.Figure()
        for mtd in [m for m in ("Transfer", "Tunai") if m in pr.columns] + [m for m in pr.columns if m not in ("Transfer", "Tunai")]:
            fig.add_bar(name=mtd, y=list(pr.index), x=pr[mtd].values, orientation="h",
                        marker=dict(color={"Transfer": BLUE, "Tunai": ORANGE}.get(mtd, GRAY_D), line=dict(color="white", width=1.5)),
                        text=[pct(v) if v > 0.06 else "" for v in pr[mtd].values], textposition="inside", insidetextanchor="middle",
                        textfont=dict(color="white", size=11), customdata=pv[mtd].values,
                        hovertemplate="<b>%{y}</b><br>" + mtd + ": %{x:.1%} (%{customdata} transaksi)<extra></extra>")
        rapikan(fig, "8 · Metode bayar di tiap saluran (% transaksi)", tinggi=TINGGI_B3, lebar=JUDUL_SEMPIT)
        fig.update_layout(barmode="stack", bargap=0.45, legend=dict(orientation="h", x=0.5, xanchor="center", y=-0.12, traceorder="normal"))
        fig.update_xaxes(range=[0, 1.001], tickvals=[0, .2, .4, .6, .8, 1], tickformat=".0%", showgrid=False)
        fig.update_yaxes(autorange="reversed", showgrid=False)
        klik(fig, "g8", "f_sal", "y")
        bagian = []
        for s in pr.index:
            mdom = pr.loc[s].idxmax()
            bagian.append("%s transaksi %s dibayar %s" % (pct(pr.loc[s, mdom]), s, mdom.lower()))
        insight("Sebanyak " + ", ".join(bagian) + ".")

# ------------------------------------------------------------------ tab data
with tab_data:
    tampil = p[["ID Transaksi", "Tanggal", "Kecamatan", "Kategori Produk", "Jenis Produk", "Ukuran", "Jumlah",
                "Harga Satuan", "Total", "Saluran Penjualan", "Metode Pembayaran"]]
    st.dataframe(tampil, width="stretch", hide_index=True, height=520)
    st.download_button("Unduh data terfilter (CSV)", tampil.to_csv(index=False).encode("utf-8-sig"),
                       file_name="penjualan_bkmt_terfilter.csv", mime="text/csv")

st.caption("Sumber data: [Data Penjualan BKMT Kab. Kotabaru (Kaggle)](https://www.kaggle.com/datasets/mghazirakhmadi/data-penjualan-bkmt-kab-kotabaru) · "
           "Muhammad Ghazi Rakhmadi · 2410817310009 · UAS Visualisasi Data")
