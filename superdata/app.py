from __future__ import annotations

from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st

from pipeline import CleaningOptions, build_profile, clean_dataframe, load_table, quality_score


st.set_page_config(page_title="SuperData Atelier", page_icon="◈", layout="wide")

st.markdown(
    """
    <style>
    :root { --ink:#15223a; --muted:#667085; --indigo:#4f46e5; --line:#d9e1ec; --paper:#f4f7fb; }
    .stApp { background: var(--paper); color: var(--ink); }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1280px; padding-top: 2.2rem; padding-bottom: 4rem; }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.035em; }
    h1 { font-family: Georgia, 'Times New Roman', serif; font-size: clamp(2.4rem, 6vw, 5rem) !important; line-height:.94 !important; }
    .eyebrow { color:var(--indigo); font:700 .76rem/1.2 ui-monospace,Consolas,monospace; letter-spacing:.14em; text-transform:uppercase; }
    .intro { color:var(--muted); font-size:1.05rem; max-width:690px; line-height:1.65; }
    .pipeline { display:grid; grid-template-columns:repeat(3,1fr); margin:2rem 0 2.4rem; border:1px solid var(--line); background:white; }
    .pipeline div { padding:1rem 1.2rem; border-right:1px solid var(--line); }
    .pipeline div:last-child { border-right:0; }
    .pipeline b { color:var(--indigo); font-family:ui-monospace,Consolas,monospace; margin-right:.5rem; }
    [data-testid="stFileUploader"] { background:white; border:1px solid var(--line); padding:1rem; }
    [data-testid="stMetric"] { background:white; border:1px solid var(--line); padding:1rem 1.1rem; }
    [data-testid="stMetricValue"] { color:var(--ink); font-family:Georgia,serif; }
    .stButton>button, .stDownloadButton>button { border-radius:6px; border:1px solid var(--indigo); }
    .stTabs [data-baseweb="tab-list"] { gap:1.25rem; border-bottom:1px solid var(--line); }
    .stTabs [data-baseweb="tab"] { background:transparent; padding-left:0; padding-right:0; }
    @media (max-width:700px) { .pipeline { grid-template-columns:1fr; } .pipeline div { border-right:0; border-bottom:1px solid var(--line); } }
    </style>
    """,
    unsafe_allow_html=True,
)


def to_excel_bytes(df: pd.DataFrame) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="donnees_propres")
    return output.getvalue()


st.markdown('<div class="eyebrow">SuperData / Atelier automatisé</div>', unsafe_allow_html=True)
st.title("Déposez. Contrôlez. Analysez.")
st.markdown(
    '<p class="intro">Transformez un fichier brut en jeu de données fiable, documenté et prêt pour vos analyses. '
    "Chaque correction reste visible et téléchargeable.</p>",
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="pipeline"><div><b>01</b> Brut</div><div><b>02</b> Nettoyé & contrôlé</div><div><b>03</b> Prêt à analyser</div></div>',
    unsafe_allow_html=True,
)

uploaded = st.file_uploader(
    "Déposer un fichier",
    type=["csv", "xlsx", "xls", "parquet", "json"],
    help="Le fichier original n’est jamais modifié.",
)

if uploaded is None:
    st.info("Commencez avec un fichier CSV, Excel, Parquet ou JSON. Un aperçu apparaîtra ici.")
    st.stop()

try:
    raw_df = load_table(uploaded.getvalue(), uploaded.name)
except Exception as error:
    st.error(f"Le fichier n’a pas pu être lu : {error}")
    st.stop()

with st.sidebar:
    st.header("Règles de nettoyage")
    normalize = st.toggle("Uniformiser les colonnes", value=True)
    trim = st.toggle("Retirer les espaces inutiles", value=True)
    nulls = st.toggle("Reconnaître les valeurs vides", value=True)
    duplicates = st.toggle("Supprimer les doublons exacts", value=True)
    infer = st.toggle("Déduire nombres et dates", value=True)
    missing_numeric = st.selectbox("Nombres manquants", ["Conserver", "Médiane", "Moyenne"])
    st.caption("Les règles sont appliquées à une copie. Le fichier source reste intact.")

options = CleaningOptions(normalize, trim, nulls, duplicates, infer, missing_numeric)
clean_df, cleaning_log = clean_dataframe(raw_df, options)
raw_score, clean_score = quality_score(raw_df), quality_score(clean_df)

metric_cols = st.columns(4)
metric_cols[0].metric("Lignes", f"{len(clean_df):,}".replace(",", " "), delta=len(clean_df) - len(raw_df))
metric_cols[1].metric("Colonnes", len(clean_df.columns))
metric_cols[2].metric("Qualité", f"{clean_score}/100", delta=clean_score - raw_score)
metric_cols[3].metric("Valeurs manquantes", int(clean_df.isna().sum().sum()))

preview_tab, quality_tab, charts_tab, export_tab = st.tabs(
    ["Aperçu", "Qualité", "Visualisations", "Exporter"]
)

with preview_tab:
    st.subheader("Données nettoyées")
    st.dataframe(clean_df.head(500), use_container_width=True, hide_index=True)
    if len(clean_df) > 500:
        st.caption("Aperçu limité aux 500 premières lignes.")

with quality_tab:
    left, right = st.columns([1.55, 1])
    with left:
        st.subheader("Profil des colonnes")
        st.dataframe(build_profile(clean_df), use_container_width=True, hide_index=True)
    with right:
        st.subheader("Journal de transformation")
        st.dataframe(pd.DataFrame(cleaning_log), use_container_width=True, hide_index=True)
        st.caption(f"Score avant nettoyage : {raw_score}/100 · après : {clean_score}/100")

with charts_tab:
    numeric_columns = list(clean_df.select_dtypes(include="number").columns)
    categorical_columns = list(clean_df.select_dtypes(include=["object", "string", "category"]).columns)
    if numeric_columns:
        selected = st.selectbox("Variable numérique", numeric_columns)
        chart_df = clean_df[[selected]].dropna()
        st.plotly_chart(
            px.histogram(chart_df, x=selected, marginal="box", color_discrete_sequence=["#4f46e5"], template="plotly_white"),
            use_container_width=True,
        )
    if categorical_columns:
        selected_category = st.selectbox("Variable catégorielle", categorical_columns)
        counts = clean_df[selected_category].fillna("Valeur manquante").astype(str).value_counts().head(15).reset_index()
        counts.columns = [selected_category, "Nombre"]
        st.plotly_chart(
            px.bar(counts, x="Nombre", y=selected_category, orientation="h", color_discrete_sequence=["#0f766e"], template="plotly_white"),
            use_container_width=True,
        )
    if not numeric_columns and not categorical_columns:
        st.info("Aucune colonne compatible avec les graphiques automatiques.")

with export_tab:
    st.subheader("Récupérer les résultats")
    st.write("Les exports contiennent les données après application des règles affichées dans la barre latérale.")
    csv_bytes = clean_df.to_csv(index=False).encode("utf-8-sig")
    parquet_buffer = BytesIO()
    clean_df.to_parquet(parquet_buffer, index=False)
    download_cols = st.columns(3)
    download_cols[0].download_button("Télécharger CSV", csv_bytes, "donnees_nettoyees.csv", "text/csv", use_container_width=True)
    download_cols[1].download_button("Télécharger Excel", to_excel_bytes(clean_df), "donnees_nettoyees.xlsx", use_container_width=True)
    download_cols[2].download_button("Télécharger Parquet", parquet_buffer.getvalue(), "donnees_nettoyees.parquet", use_container_width=True)

