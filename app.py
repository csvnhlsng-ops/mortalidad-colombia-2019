# ============================================================
# 1) Importaciones y configuración
# ============================================================
from dash import Dash, html, dcc
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import unicodedata

app = Dash(__name__)
app.title = "Mortalidad en Colombia 2019"

# ============================================================
# 2) Carga y preparación de datos
# ============================================================

# Rutas
path_mortalidad = "data/NoFetales_2019.xlsx"
path_codigos    = "data/CodigosMuerte.xlsx"
path_divipola   = "data/Divipola.xlsx"

# Lectura
mortalidad = pd.read_excel(path_mortalidad, sheet_name="No_Fetales_2019")
codigos    = pd.read_excel(path_codigos,    sheet_name="Final")
divipola   = pd.read_excel(path_divipola,   sheet_name="Hoja3")

# Limpieza de nombres
def norm_cols(df):
    return df.rename(columns=lambda c: c.upper().strip().replace(" ", "_"))

mortalidad = norm_cols(mortalidad)
codigos    = norm_cols(codigos)
divipola   = norm_cols(divipola)

# ------------------------------------------------------------
# Normalización de claves y códigos
# ------------------------------------------------------------
mortalidad["COD_DEPARTAMENTO"] = mortalidad["COD_DEPARTAMENTO"].astype(str).str.strip().str.zfill(2)
mortalidad["COD_MUNICIPIO"]    = mortalidad["COD_MUNICIPIO"].astype(str).str.strip().str.zfill(3)
mortalidad["COD_DANE"]         = mortalidad["COD_DEPARTAMENTO"] + mortalidad["COD_MUNICIPIO"]

# Detectar columna de código Divipola
divi_code_col = None
for c in ["CÓDIGO_DEPARTAMENTO", "CODIGO_DEPARTAMENTO", "CÓDIGO", "CODIGO"]:
    if c in divipola.columns:
        divi_code_col = c
        break
if divi_code_col is None:
    raise RuntimeError("No se encontró columna de código DANE en Divipola.")

divipola[divi_code_col] = divipola[divi_code_col].astype(str).str.strip().str.zfill(5)

# ------------------------------------------------------------
# Coordenadas
# ------------------------------------------------------------
for col in ["LATITUD", "LONGITUD"]:
    if col in divipola.columns:
        divipola[col] = divipola[col].astype(str).str.replace(",", ".", regex=False)
        divipola[col] = pd.to_numeric(divipola[col], errors="coerce")

# ============================================================
# 3) Uniones y limpieza final
# ============================================================

cols_divi_keep = [divi_code_col]
for c in ["NOMBRE_DEPARTAMENTO", "NOMBRE", "LATITUD", "LONGITUD"]:
    if c in divipola.columns:
        cols_divi_keep.append(c)

mortalidad_geo = mortalidad.merge(
    divipola[cols_divi_keep],
    how="left",
    left_on="COD_DANE",
    right_on=divi_code_col
)

# Unión con catálogo CIE-10
cols_cod_keep = []
if "CÓDIGO_DE_LA_CIE-10_CUATRO_CARACTERES" in codigos.columns:
    cols_cod_keep.append("CÓDIGO_DE_LA_CIE-10_CUATRO_CARACTERES")
if "DESCRIPCION__DE_CÓDIGOS_MORTALIDAD_A_CUATRO_CARACTERES" in codigos.columns:
    cols_cod_keep.append("DESCRIPCION__DE_CÓDIGOS_MORTALIDAD_A_CUATRO_CARACTERES")

if cols_cod_keep:
    mortalidad_geo = mortalidad_geo.merge(
        codigos[cols_cod_keep],
        how="left",
        left_on="COD_MUERTE",
        right_on="CÓDIGO_DE_LA_CIE-10_CUATRO_CARACTERES"
    )

rename_map = {}
if "NOMBRE_DEPARTAMENTO" in mortalidad_geo.columns: rename_map["NOMBRE_DEPARTAMENTO"] = "DEPARTAMENTO"
if "NOMBRE" in mortalidad_geo.columns:               rename_map["NOMBRE"] = "MUNICIPIO"
if "DESCRIPCION__DE_CÓDIGOS_MORTALIDAD_A_CUATRO_CARACTERES" in mortalidad_geo.columns:
    rename_map["DESCRIPCION__DE_CÓDIGOS_MORTALIDAD_A_CUATRO_CARACTERES"] = "CAUSA_MUERTE"
mortalidad_geo = mortalidad_geo.rename(columns=rename_map)

if "DEPARTAMENTO" in mortalidad_geo.columns:
    mortalidad_geo["DEPARTAMENTO"] = (
        mortalidad_geo["DEPARTAMENTO"]
        .astype(str)
        .str.upper()
        .apply(lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode("utf-8"))
    )

# ============================================================
# 4) Figuras
# ============================================================

# ---- 4.1 Mapa ----
# ============================================================
# 4️⃣ Mapa de Mortalidad por Departamento (interactivo con Plotly)
# ============================================================
import geopandas as gpd
import plotly.express as px

# 1️⃣ Leer el shapefile del MGN
path_shp = "data/MGN_DPTO_POLITICO.shp"
shp_dptos = gpd.read_file(path_shp)

# 2️⃣ Asegurar códigos en formato string con ceros a la izquierda
shp_dptos["DPTO_CCDGO"] = shp_dptos["DPTO_CCDGO"].astype(str).str.zfill(2)
mortalidad_geo["COD_DEPARTAMENTO"] = mortalidad_geo["COD_DEPARTAMENTO"].astype(str).str.zfill(2)

# 3️⃣ Calcular total de muertes por departamento
df_mapa = (
    mortalidad_geo.groupby("COD_DEPARTAMENTO")
    .size()
    .reset_index(name="TOTAL_MUERTES")
)

# 4️⃣ Unir con geometría
df_mapa_geo = shp_dptos.merge(
    df_mapa,
    how="left",
    left_on="DPTO_CCDGO",
    right_on="COD_DEPARTAMENTO"
)

# 5️⃣ Reemplazar nulos (departamentos sin datos)
df_mapa_geo["TOTAL_MUERTES"] = df_mapa_geo["TOTAL_MUERTES"].fillna(0)

# 6️⃣ Crear mapa interactivo
fig_mapa = px.choropleth_mapbox(
    df_mapa_geo,
    geojson=df_mapa_geo.__geo_interface__,
    locations=df_mapa_geo.index,
    color="TOTAL_MUERTES",
    hover_name="DPTO_CNMBR",
    hover_data={"TOTAL_MUERTES": ":,", "DPTO_CCDGO": False},
    color_continuous_scale="Reds",
    mapbox_style="carto-positron",
    center={"lat": 4.5, "lon": -74.1},
    zoom=4.3,
    title="Mapa Interactivo de Mortalidad por Departamento – 2019"
)

# 7️⃣ Estilo visual
fig_mapa.update_layout(
    margin={"r": 10, "t": 60, "l": 10, "b": 10},
    title_font=dict(size=18, color="#003366"),
    coloraxis_colorbar=dict(
        title="Total de<br>muertes",
        ticksuffix="",
        showticksuffix="last"
    )
)

# ---- 4.2 Tendencia mensual ----
if "MES" in mortalidad_geo.columns and mortalidad_geo["MES"].notna().any():
    df_lineas = (
        mortalidad_geo.dropna(subset=["MES"])
        .groupby("MES")
        .size()
        .reset_index(name="MUERTES")
    )
    df_lineas = df_lineas.sort_values("MES")
    df_lineas["MES"] = df_lineas["MES"].astype(int)
    df_lineas["VAR_ABS"] = df_lineas["MUERTES"].diff().round(0)
    df_lineas["VAR_PCT"] = (df_lineas["MUERTES"].pct_change() * 100).round(1)

    meses_labels = {
        1:"Enero",2:"Febrero",3:"Marzo",4:"Abril",5:"Mayo",6:"Junio",
        7:"Julio",8:"Agosto",9:"Septiembre",10:"Octubre",11:"Noviembre",12:"Diciembre"
    }
    df_lineas["MES_NOMBRE"] = df_lineas["MES"].map(meses_labels)

    def etiqueta_variacion(v):
        if pd.isna(v):   return ""
        if v > 0:        return f"▲ {v:.1f}%"
        if v < 0:        return f"▼ {abs(v):.1f}%"
        return "—"
    df_lineas["VAR_LABEL"] = df_lineas["VAR_PCT"].apply(etiqueta_variacion)

    fig_lineas = go.Figure()
    fig_lineas.add_trace(go.Scatter(
        x=df_lineas["MES_NOMBRE"], y=df_lineas["MUERTES"],
        name="Muertes", mode="lines+markers+text",
        line=dict(color="#004B8D", width=3),
        marker=dict(size=8, color="#004B8D", line=dict(width=1, color="white")),
        text=df_lineas["VAR_LABEL"], textposition="top center",
        hovertemplate="<b>%{x}</b><br>Muertes: %{y:,}<br>Variación absoluta: %{customdata[0]:+,.0f}<br>Variación porcentual: %{customdata[1]:+.1f}%<extra></extra>",
        customdata=df_lineas[["VAR_ABS","VAR_PCT"]].fillna(0).values
    ))
    fig_lineas.add_trace(go.Scatter(
        x=df_lineas["MES_NOMBRE"], y=df_lineas["VAR_PCT"],
        name="Variación % mensual", mode="lines+markers",
        line=dict(color="#FF8C00", width=2, dash="dot"),
        marker=dict(size=7, color="#FF8C00"),
        yaxis="y2",
        hovertemplate="<b>%{x}</b><br>Variación porcentual: %{y:+.1f}%<extra></extra>"
    ))
    fig_lineas.update_layout(
        title="Tendencia mensual de muertes y variación porcentual – 2019",
        template="simple_white",
        font=dict(family="Arial", size=13),
        title_font=dict(size=18, color="#003366"),
        xaxis=dict(showgrid=False, tickangle=-45, title="Mes"),
        yaxis=dict(title="Número de muertes", showgrid=True, gridcolor="lightgray"),
        yaxis2=dict(title="Variación mensual (%)", overlaying="y", side="right", showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        margin=dict(l=60, r=60, t=80, b=80)
    )
    max_inc = df_lineas.loc[df_lineas["VAR_PCT"].idxmax()]
    max_dec = df_lineas.loc[df_lineas["VAR_PCT"].idxmin()]
    nota_lineas = (
        f"📈 **Análisis:** El mes con mayor incremento fue **{max_inc['MES_NOMBRE']}** "
        f"(+{max_inc['VAR_PCT']:.1f}%, +{int(max_inc['VAR_ABS']):,} muertes). "
        f"El mayor descenso ocurrió en **{max_dec['MES_NOMBRE']}** "
        f"({max_dec['VAR_PCT']:.1f}%, {int(max_dec['VAR_ABS']):,} muertes)."
    )
else:
    fig_lineas = go.Figure()
    fig_lineas.update_layout(title="Muertes por Mes (2019) – sin columna MES")
    nota_lineas = "Sin datos mensuales disponibles."

# ---- 4.3 Top 5 homicidios ----
if "MANERA_MUERTE" in mortalidad_geo.columns:
    mortalidad_geo["MANERA_MUERTE"] = (
        mortalidad_geo["MANERA_MUERTE"]
        .astype(str).str.strip().str.upper()
        .apply(lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode("utf-8"))
    )
else:
    mortalidad_geo["MANERA_MUERTE"] = pd.NA

df_homicidios = mortalidad_geo[
    (mortalidad_geo["MANERA_MUERTE"] == "HOMICIDIO") &
    (mortalidad_geo.get("MUNICIPIO").notna())
]
top5_homicidios = (
    df_homicidios.groupby(["DEPARTAMENTO", "MUNICIPIO"], dropna=False)
    .size().reset_index(name="TOTAL_HOMICIDIOS")
    .sort_values("TOTAL_HOMICIDIOS", ascending=False)
    .head(5)
)

if not top5_homicidios.empty:
    fig_barras_violentas = px.bar(
        top5_homicidios, x="TOTAL_HOMICIDIOS", y="MUNICIPIO",
        orientation="h", color="TOTAL_HOMICIDIOS",
        color_continuous_scale="Reds", text="TOTAL_HOMICIDIOS",
        title="Top 5 ciudades con mayor número de homicidios – 2019"
    )
    fig_barras_violentas.update_traces(texttemplate="%{text:,}", textposition="outside")
    fig_barras_violentas.update_layout(
        template="simple_white", xaxis_title="Número de homicidios",
        yaxis_title="Ciudad", yaxis=dict(categoryorder="total ascending"),
        coloraxis_showscale=False, font=dict(family="Arial", size=13),
        title_font=dict(size=18, color="#8B0000"), margin=dict(l=110, r=50, t=80, b=50)
    )
    max_city = top5_homicidios.iloc[0]
    nota_violentas = (
        f"⚠️ **Análisis:** La ciudad con mayor número de homicidios fue **{max_city['MUNICIPIO']}** "
        f"({int(max_city['TOTAL_HOMICIDIOS']):,} casos)."
    )
else:
    fig_barras_violentas = go.Figure()
    fig_barras_violentas.update_layout(
        title="Top 5 ciudades con mayor número de homicidios – (sin datos suficientes)",
        template="simple_white"
    )
    nota_violentas = "⚠️ No se encontraron registros de homicidios con municipio asignado."

# ---- 4.4 Ciudades con menor mortalidad ----
if "MUNICIPIO" in mortalidad_geo.columns:
    mortalidad_geo["MUNICIPIO"] = (
        mortalidad_geo["MUNICIPIO"].astype(str).str.strip().str.upper()
        .apply(lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode("utf-8"))
    )
    df_mortalidad_mun = (
        mortalidad_geo[mortalidad_geo["MUNICIPIO"].notna() & (mortalidad_geo["MUNICIPIO"] != "")]
        .groupby("MUNICIPIO").size().reset_index(name="TOTAL_MUERTES")
    )
    df_mortalidad_mun = df_mortalidad_mun[df_mortalidad_mun["TOTAL_MUERTES"] > 0]

    if len(df_mortalidad_mun) >= 2:
        df_menor = df_mortalidad_mun.nsmallest(10, "TOTAL_MUERTES")
        fig_pie_baja = go.Figure(data=[go.Pie(
            labels=df_menor["MUNICIPIO"],
            values=df_menor["TOTAL_MUERTES"],
            textinfo="label+percent",
            marker=dict(colors=px.colors.sequential.Blues_r),
            pull=[0.07 if i == 0 else 0 for i in range(len(df_menor))],
            hovertemplate="<b>%{label}</b><br>Muertes: %{value}<br>Porcentaje: %{percent}<extra></extra>"
        )])
        fig_pie_baja.update_layout(
            title="10 ciudades con menor número de muertes – 2019",
            template="simple_white",
            title_font=dict(size=18, color="#003366"),
            font=dict(family="Arial", size=13),
            margin=dict(l=50, r=50, t=80, b=50),
            showlegend=True
        )
        ciudad_min = df_menor.iloc[0]
        nota_baja = (
            f"💙 **Análisis:** La ciudad con menor número de muertes fue **_{ciudad_min['MUNICIPIO'].title()}_**, "
            f"con solo **{int(ciudad_min['TOTAL_MUERTES']):,} casos registrados** durante el 2019."
        )
    else:
        fig_pie_baja = go.Figure()
        fig_pie_baja.update_layout(title="Sin datos suficientes", template="simple_white")
        nota_baja = "⚠️ No hay suficientes ciudades válidas para graficar."
else:
    fig_pie_baja = go.Figure()
    nota_baja = "⚠️ No se encontró la columna MUNICIPIO."

# ============================================================
# 4.6 Tabla: Principales causas de muerte en Colombia
# ============================================================

# Validar columnas necesarias
if all(col in mortalidad_geo.columns for col in ["COD_MUERTE", "CAUSA_MUERTE"]):
    df_causas = (
        mortalidad_geo[mortalidad_geo["CAUSA_MUERTE"].notna()]
        .groupby(["COD_MUERTE", "CAUSA_MUERTE"])
        .size()
        .reset_index(name="TOTAL_CASOS")
        .sort_values("TOTAL_CASOS", ascending=False)
        .head(10)
    )

    # Crear figura tipo tabla
    fig_tabla_causas = go.Figure(
        data=[
            go.Table(
                header=dict(
                    values=["<b>Código CIE-10</b>", "<b>Causa de Muerte</b>", "<b>Total de Casos</b>"],
                    fill_color="#003366",
                    font=dict(color="white", size=13),
                    align="center",
                    height=32
                ),
                cells=dict(
                    values=[
                        df_causas["COD_MUERTE"],
                        df_causas["CAUSA_MUERTE"],
                        df_causas["TOTAL_CASOS"].map("{:,}".format)
                    ],
                    fill_color=[["#f9fbff" if i % 2 == 0 else "#eef3fa" for i in range(len(df_causas))]],
                    align=["center", "left", "right"],
                    font=dict(color="#222", size=12),
                    height=28
                )
            )
        ]
    )

    fig_tabla_causas.update_layout(
        title="Top 10 causas de muerte en Colombia – 2019",
        title_font=dict(size=18, color="#003366"),
        margin=dict(l=30, r=30, t=60, b=30),
        height=450,
        template="simple_white"
    )

    # Nota analítica
    causa_top = df_causas.iloc[0]
    total_muertes = mortalidad_geo.shape[0]
    participacion = (causa_top["TOTAL_CASOS"] / total_muertes) * 100
    nota_causas = (
        f"🩺 **Análisis:** La principal causa de muerte en 2019 fue **_{causa_top['CAUSA_MUERTE']}_** "
        f"(código **{causa_top['COD_MUERTE']}**), con **{int(causa_top['TOTAL_CASOS']):,} casos**, "
        f"lo que representa aproximadamente **{participacion:.1f}%** del total nacional."
    )

else:
    fig_tabla_causas = go.Figure()
    fig_tabla_causas.update_layout(
        title="Top 10 causas de muerte – (sin datos disponibles)",
        template="simple_white"
    )
    nota_causas = "⚠️ No se encontraron columnas 'COD_MUERTE' y/o 'CAUSA_MUERTE' en la base de datos."

# ============================================================
# 4.7 Muertes por sexo y departamento – ordenada y sin NaN
# ============================================================

if all(col in mortalidad_geo.columns for col in ["SEXO", "DEPARTAMENTO"]):

    # --- Limpieza de SEXO ---
    sexo_map = {
        "M": "MASCULINO", "F": "FEMENINO",
        "1": "MASCULINO", "2": "FEMENINO",
        "HOMBRE": "MASCULINO", "MUJER": "FEMENINO"
    }
    mortalidad_geo["SEXO"] = (
        mortalidad_geo["SEXO"]
        .astype("string")                         # preserva NaN reales
        .str.strip()
        .str.upper()
        .replace(sexo_map)
    )

    # --- Limpieza de DEPARTAMENTO preservando NaN (clave para no crear 'NAN') ---
    dep = mortalidad_geo["DEPARTAMENTO"].astype("string")
    mask_dep = dep.notna()
    dep_norm = dep.copy()
    dep_norm.loc[mask_dep] = (
        dep.loc[mask_dep]
        .str.strip()
        .str.upper()
        .map(lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode("utf-8"))
    )
    mortalidad_geo["DEPARTAMENTO"] = dep_norm

    # --- Filtrar filas válidas: sin NaN reales ni strings vacíos/‘NAN’ accidentales ---
    df_valid = mortalidad_geo[
        mortalidad_geo["DEPARTAMENTO"].notna() &
        mortalidad_geo["SEXO"].notna() &
        (mortalidad_geo["DEPARTAMENTO"] != "") &
        (mortalidad_geo["DEPARTAMENTO"].str.upper() != "NAN")
    ].copy()

    # --- Agrupar (SEXO x DEPTO) ---
    df_sexo = (
        df_valid
        .groupby(["DEPARTAMENTO", "SEXO"])
        .size()
        .reset_index(name="TOTAL_MUERTES")
    )

    # --- Pivotear a columnas MASC/FEM y calcular totales y % ---
    df_pivot = df_sexo.pivot(index="DEPARTAMENTO", columns="SEXO", values="TOTAL_MUERTES").fillna(0)
    for sexo in ["MASCULINO", "FEMENINO"]:
        if sexo not in df_pivot.columns:
            df_pivot[sexo] = 0

    df_pivot["TOTAL_DEP"] = df_pivot["MASCULINO"] + df_pivot["FEMENINO"]
    # quitar departamentos sin datos (TOTAL_DEP = 0)
    df_pivot = df_pivot[df_pivot["TOTAL_DEP"] > 0]

    df_pivot["PCT_MASC"] = (df_pivot["MASCULINO"] / df_pivot["TOTAL_DEP"]) * 100
    df_pivot["PCT_FEM"]  = (df_pivot["FEMENINO"] / df_pivot["TOTAL_DEP"]) * 100

    # --- Orden final: mayor a menor por TOTAL_DEP ---
    df_plot = (
        df_pivot
        .sort_values("TOTAL_DEP", ascending=False)
        .reset_index()
    )

    # --- Hover enriquecido: porcentajes y valores absolutos ---
    hover_text = []
    for _, r in df_plot.iterrows():
        hover_text.append(
            f"<b>{r['DEPARTAMENTO'].title()}</b><br>"
            f"👨 Masculino: {r['PCT_MASC']:.1f}% ({int(r['MASCULINO']):,} muertes)<br>"
            f"👩 Femenino: {r['PCT_FEM']:.1f}% ({int(r['FEMENINO']):,} muertes)<br>"
            f"🕯️ Total: {int(r['TOTAL_DEP']):,} muertes"
        )

    fig_apiladas_sexo = go.Figure()

    fig_apiladas_sexo.add_trace(go.Bar(
        y=df_plot["DEPARTAMENTO"],
        x=df_plot["PCT_MASC"],
        orientation="h",
        name="Masculino",
        marker=dict(color="#004B8D"),
        text=[f"{v:.1f}%" for v in df_plot["PCT_MASC"]],
        textposition="inside",
        insidetextanchor="middle",
        hovertext=hover_text,
        hoverinfo="text"
    ))

    fig_apiladas_sexo.add_trace(go.Bar(
        y=df_plot["DEPARTAMENTO"],
        x=df_plot["PCT_FEM"],
        orientation="h",
        name="Femenino",
        marker=dict(color="#FF8C00"),
        text=[f"{v:.1f}%" for v in df_plot["PCT_FEM"]],
        textposition="inside",
        insidetextanchor="middle",
        hovertext=hover_text,
        hoverinfo="text"
    ))

    # 🔑 Clave del orden: categoryorder='array' + categoryarray EXACTO (sin autorange reversed)
    fig_apiladas_sexo.update_layout(
        barmode="stack",
        title="Distribución porcentual de muertes por sexo y departamento – 2019",
        template="simple_white",
        font=dict(family="Arial", size=12),
        title_font=dict(size=18, color="#003366"),
        yaxis=dict(
            title="Departamento",
            categoryorder="array",
            categoryarray=df_plot["DEPARTAMENTO"].tolist()  # ya viene de mayor a menor TOTAL_DEP
        ),
        xaxis=dict(
            title="Porcentaje (%)",
            range=[0, 100],
            showgrid=True,
            gridcolor="lightgray"
        ),
        margin=dict(l=200, r=40, t=80, b=60),
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5, title="")
    )

    # --- Nota analítica ---
    total_h = int(df_plot["MASCULINO"].sum())
    total_f = int(df_plot["FEMENINO"].sum())
    total_g = total_h + total_f
    sexo_pred = "MASCULINO" if total_h > total_f else "FEMENINO"
    pct_pred = (max(total_h, total_f) / total_g) * 100
    dep_top  = df_plot.iloc[0]["DEPARTAMENTO"].title()

    nota_sexo = (
        f"🧍‍♂️🧍‍♀️ **Análisis:** En 2019, el sexo con mayor proporción de muertes fue **{sexo_pred}** "
        f"(**{pct_pred:.1f}%** del total). "
        f"El departamento con más fallecimientos fue **{dep_top}**."
    )

else:
    fig_apiladas_sexo = go.Figure()
    fig_apiladas_sexo.update_layout(
        title="Distribución porcentual de muertes por sexo y departamento – (sin datos disponibles)",
        template="simple_white"
    )
    nota_sexo = "⚠️ No se encontraron columnas 'SEXO' y/o 'DEPARTAMENTO' en la base de datos."

# ============================================================
# 4.8 Distribución de muertes por grupo etario (GRUPO_EDAD1)
# ============================================================

if "GRUPO_EDAD1" in mortalidad_geo.columns:
    # --- Conversión a numérica (maneja texto o NaN) ---
    mortalidad_geo["GRUPO_EDAD1"] = pd.to_numeric(
        mortalidad_geo["GRUPO_EDAD1"], errors="coerce"
    )

    # --- Mapeo DANE → Categorías y Rango aproximado ---
    rangos_dane = {
        (0, 4): "Mortalidad neonatal",
        (5, 6): "Mortalidad infantil",
        (7, 8): "Primera infancia",
        (9, 10): "Niñez",
        (11, 11): "Adolescencia",
        (12, 13): "Juventud",
        (14, 16): "Adultez temprana",
        (17, 19): "Adultez intermedia",
        (20, 24): "Vejez",
        (25, 28): "Longevidad / Centenarios",
        (29, 29): "Edad desconocida"
    }

    def clasificar_grupo(valor):
        if pd.isna(valor):
            return "Edad desconocida"
        for (inicio, fin), nombre in rangos_dane.items():
            if inicio <= valor <= fin:
                return nombre
        return "Edad desconocida"

    mortalidad_geo["GRUPO_ETARIO"] = mortalidad_geo["GRUPO_EDAD1"].apply(clasificar_grupo)

    # --- Agrupación y conteo ---
    df_edad = (
        mortalidad_geo.groupby("GRUPO_ETARIO")
        .size()
        .reset_index(name="TOTAL_MUERTES")
    )

    # --- Orden lógico según el ciclo vital ---
    orden_ciclo = [
        "Mortalidad neonatal",
        "Mortalidad infantil",
        "Primera infancia",
        "Niñez",
        "Adolescencia",
        "Juventud",
        "Adultez temprana",
        "Adultez intermedia",
        "Vejez",
        "Longevidad / Centenarios",
        "Edad desconocida"
    ]

    df_edad["GRUPO_ETARIO"] = pd.Categorical(df_edad["GRUPO_ETARIO"], categories=orden_ciclo, ordered=True)
    df_edad = df_edad.sort_values("GRUPO_ETARIO")

    # --- Diccionario de rangos aproximados ---
    rangos_texto = {
        "Mortalidad neonatal": "Menor de 1 mes",
        "Mortalidad infantil": "1 a 11 meses",
        "Primera infancia": "1 a 4 años",
        "Niñez": "5 a 14 años",
        "Adolescencia": "15 a 19 años",
        "Juventud": "20 a 29 años",
        "Adultez temprana": "30 a 44 años",
        "Adultez intermedia": "45 a 59 años",
        "Vejez": "60 a 84 años",
        "Longevidad / Centenarios": "85 a 100+ años",
        "Edad desconocida": "Sin información"
    }

    df_edad["RANGO_EDAD"] = df_edad["GRUPO_ETARIO"].map(rangos_texto)

    # --- Calcular porcentaje y etiquetas ---
    total_muertes = df_edad["TOTAL_MUERTES"].sum()
    df_edad["PCT"] = (df_edad["TOTAL_MUERTES"] / total_muertes * 100).round(1)
    df_edad["LABEL"] = df_edad.apply(lambda x: f"{x['TOTAL_MUERTES']:,} ({x['PCT']:.1f}%)", axis=1)

    # --- Gráfico de barras horizontales con hover enriquecido ---
    fig_hist_edad = px.bar(
        df_edad,
        y="GRUPO_ETARIO",
        x="TOTAL_MUERTES",
        orientation="h",
        color="PCT",
        color_continuous_scale="Blues",
        text="LABEL",
        title="Distribución de muertes por grupo etario – 2019"
    )

    fig_hist_edad.update_traces(
        textposition="outside",
        hovertemplate="<b>%{y}</b><br>%{customdata[0]}<br>Muertes: %{x:,}<br>Porcentaje: %{marker.color:.1f}%<extra></extra>",
        customdata=df_edad[["RANGO_EDAD"]].values
    )

    fig_hist_edad.update_layout(
        template="simple_white",
        font=dict(family="Arial", size=12),
        title_font=dict(size=18, color="#003366"),
        xaxis_title="Número de muertes",
        yaxis_title="Grupo etario (ciclo de vida)",
        coloraxis_showscale=False,
        margin=dict(l=160, r=60, t=80, b=60)
    )

    # --- Nota analítica automática ---
    top_etario = df_edad.loc[df_edad["TOTAL_MUERTES"].idxmax()]
    nota_edad = (
        f"👶🧓 **Análisis:** El grupo etario con mayor número de muertes fue **{top_etario['GRUPO_ETARIO']}**, "
        f"representando el **{top_etario['PCT']:.1f}%** del total nacional. "
        f"Esto sugiere que la mortalidad se concentra principalmente en esta etapa del ciclo de vida, "
        f"posiblemente asociada a condiciones de salud prevalentes y factores demográficos."
    )

    # --- Tabla de referencia DANE como sección colapsable ---
    tabla_referencia = html.Details([
        html.Summary("📘 Referencia de rangos de edad (clic para ver)",
                     style={'cursor': 'pointer', 'color': '#004B8D', 'fontWeight': 'bold'}),
        dcc.Markdown('''
| **Categoría** | **Rango de edad aproximado** |
|:---------------|:-----------------------------|
| Mortalidad neonatal | Menor de 1 mes |
| Mortalidad infantil | 1 a 11 meses |
| Primera infancia | 1 a 4 años |
| Niñez | 5 a 14 años |
| Adolescencia | 15 a 19 años |
| Juventud | 20 a 29 años |
| Adultez temprana | 30 a 44 años |
| Adultez intermedia | 45 a 59 años |
| Vejez | 60 a 84 años |
| Longevidad / Centenarios | 85 a 100+ años |
| Edad desconocida | Sin información |
''',
        style={'width': '85%', 'margin': '10px auto', 'color': '#333', 'fontSize': '13px'})
    ])

else:
    fig_hist_edad = go.Figure()
    fig_hist_edad.update_layout(
        title="Distribución de muertes por grupo etario – (sin columna GRUPO_EDAD1)",
        template="simple_white"
    )
    nota_edad = "⚠️ No se encontró la columna GRUPO_EDAD1 en los datos."
    tabla_referencia = html.Div()

# ============================================================
# 4.9 Pirámide de mortalidad por sexo y grupo etario
# ============================================================

if {"SEXO", "GRUPO_EDAD1"}.issubset(mortalidad_geo.columns):
    # --- Estandarización de SEXO ---
    mortalidad_geo["SEXO"] = (
        mortalidad_geo["SEXO"]
        .astype(str)
        .str.strip()
        .str.upper()
        .replace({"1": "MASCULINO", "2": "FEMENINO", "M": "MASCULINO", "F": "FEMENINO"})
    )

    # --- Clasificación etaria simplificada (agrupamos en rangos de edad amplios) ---
    mortalidad_geo["GRUPO_EDAD1"] = pd.to_numeric(mortalidad_geo["GRUPO_EDAD1"], errors="coerce")

    rangos_piramide = {
        (0, 4): "0-4 años",
        (5, 8): "5-19 años",
        (9, 13): "20-39 años",
        (14, 17): "40-59 años",
        (18, 24): "60-79 años",
        (25, 29): "80+ años"
    }

    def clasificar_piramide(v):
        if pd.isna(v):
            return "Sin dato"
        for (ini, fin), rango in rangos_piramide.items():
            if ini <= v <= fin:
                return rango
        return "Sin dato"

    mortalidad_geo["RANGO_PIRAMIDE"] = mortalidad_geo["GRUPO_EDAD1"].apply(clasificar_piramide)

    # --- Agrupar por sexo y rango ---
    df_piramide = (
        mortalidad_geo
        .groupby(["RANGO_PIRAMIDE", "SEXO"])
        .size()
        .reset_index(name="MUERTES")
    )

    # --- Cálculo de proporciones ---
    total_general = df_piramide["MUERTES"].sum()
    df_piramide["PORCENTAJE"] = (df_piramide["MUERTES"] / total_general * 100).round(2)

    # --- Transformación: Masculino negativo (para la pirámide) ---
    df_piramide["MUERTES_PLOT"] = df_piramide.apply(
        lambda x: -x["MUERTES"] if x["SEXO"] == "MASCULINO" else x["MUERTES"], axis=1
    )

    # --- Orden etario coherente ---
    orden_edades = ["0-4 años", "5-19 años", "20-39 años", "40-59 años", "60-79 años", "80+ años", "Sin dato"]
    df_piramide["RANGO_PIRAMIDE"] = pd.Categorical(df_piramide["RANGO_PIRAMIDE"], categories=orden_edades, ordered=True)
    df_piramide = df_piramide.sort_values("RANGO_PIRAMIDE")

    # --- Creación de figura ---
    fig_piramide = go.Figure()

    colores = {"MASCULINO": "#4F81BD", "FEMENINO": "#C0504D"}

    for sexo in ["MASCULINO", "FEMENINO"]:
        df_sexo = df_piramide[df_piramide["SEXO"] == sexo]
        fig_piramide.add_trace(go.Bar(
            y=df_sexo["RANGO_PIRAMIDE"],
            x=df_sexo["MUERTES_PLOT"],
            name=sexo.capitalize(),
            orientation="h",
            text=df_sexo.apply(lambda r: f"{int(r['MUERTES']):,} ({r['PORCENTAJE']:.1f}%)", axis=1),
            textposition="outside",
            hovertemplate=(
                f"<b>{sexo}</b><br>"
                "Grupo de edad: %{y}<br>"
                "Muertes: %{text}<extra></extra>"
            ),
            marker_color=colores[sexo]
        ))

    # --- Layout estético ---
    fig_piramide.update_layout(
        title="Pirámide de mortalidad por sexo y grupo etario – 2019",
        template="simple_white",
        barmode="overlay",
        bargap=0.1,
        xaxis=dict(
            title="Número de muertes (escala balanceada)",
            tickvals=[-5000, -2000, 0, 2000, 5000],
            ticktext=["5 000", "2 000", "0", "2 000", "5 000"],
            showgrid=True,
            gridcolor="lightgray",
        ),
        yaxis=dict(title="Grupo de edad", categoryorder="array", categoryarray=orden_edades),
        font=dict(family="Arial", size=13),
        title_font=dict(size=18, color="#003366"),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.25,
            xanchor="center",
            x=0.5
        ),
        margin=dict(l=80, r=80, t=80, b=80)
    )

    # --- Nota interpretativa automática ---
    top_rango = (
        df_piramide.groupby("RANGO_PIRAMIDE")["MUERTES"].sum().reset_index()
        .sort_values("MUERTES", ascending=False).iloc[0]
    )

    nota_piramide = (
        f"🧭 **Análisis:** El grupo etario con mayor mortalidad combinada fue **{top_rango['RANGO_PIRAMIDE']}**, "
        f"acumulando aproximadamente **{int(top_rango['MUERTES']):,} muertes**. "
        f"Se observa un mayor peso relativo en el sexo masculino en la mayoría de rangos etarios."
    )

else:
    fig_piramide = go.Figure()
    fig_piramide.update_layout(
        title="Pirámide de mortalidad por sexo y grupo etario – (sin columnas suficientes)",
        template="simple_white"
    )
    nota_piramide = "⚠️ No se encontraron las columnas SEXO y/o GRUPO_EDAD1 para generar la pirámide."

# ============================================================
# 5.0 Nota sobre el uso de la Inteligencia Artificial
# ============================================================

nota_ia = dcc.Markdown(
    children='''
### 🤖 Nota sobre el uso de la Inteligencia Artificial

El desarrollo de este tablero incluyó el acompañamiento de herramientas de **Inteligencia Artificial generativa (IA)**, 
utilizadas como apoyo en la redacción, depuración y optimización de código, así como en la estructuración narrativa de los análisis visuales.

La IA actuó como un **asistente de desarrollo**, permitiendo acelerar procesos de documentación y generación de insights 
sin sustituir la interpretación técnica ni el criterio analítico humano.  
Todas las decisiones sobre la limpieza de datos, estructura del tablero y análisis final fueron validadas manualmente.

---
    ''',
    style={
        'backgroundColor': '#f9f9f9',
        'border': '1px solid #e0e0e0',
        'borderRadius': '10px',
        'padding': '20px 25px',
        'margin': '40px auto 60px auto',
        'width': '90%',
        'textAlign': 'justify',
        'color': '#333',
        'fontSize': '14px',
        'boxShadow': '0px 2px 6px rgba(0,0,0,0.05)',
        'lineHeight': '1.6'
    }
)

# ---- Placeholders ----

# ============================================================
# 5️⃣ Layout del Dashboard con Tabs (profesional)
# ============================================================

# 🎨 Estilo uniforme para los títulos
estilo_titulo = {
    'color': '#003366',
    'marginTop': '25px',
    'marginBottom': '15px',
    'textAlign': 'left',
    'fontWeight': 'bold',
    'fontSize': '22px'
}

# 🎨 Estilo uniforme para las notas analíticas
estilo_nota = {
    'borderRadius': '8px',
    'padding': '12px 18px',
    'margin': '15px auto 40px auto',
    'width': '90%',
    'textAlign': 'center',
    'fontStyle': 'italic',
    'boxShadow': '0px 2px 6px rgba(0,0,0,0.05)',
    'lineHeight': '1.6'
}

# ============================================================
# Estructura principal con Tabs
# ============================================================

app.layout = html.Div([
    html.H1(
        "Análisis de Mortalidad en Colombia – 2019",
        style={
            'textAlign': 'center',
            'color': '#003366',
            'marginBottom': '5px',
            'fontWeight': 'bold'
        }
    ),
    html.H4(
        "Cristhian Camilo Buitrago Bejarano",
        style={
            'textAlign': 'center',
            'color': '#555',
            'fontStyle': 'italic',
            'marginTop': '0px',
            'marginBottom': '30px',
            'fontSize': '18px'
        }
    ),
    dcc.Tabs(
        id='tabs',
        value='tab_mapa',
        colors={'border': '#003366', 'primary': '#003366', 'background': '#f8f9fa'},
        children=[
            dcc.Tab(label='🗺️ Mapa Nacional', value='tab_mapa'),
            dcc.Tab(label='📈 Tendencias y Ciudades', value='tab_tendencia'),
            dcc.Tab(label='⚕️ Causas de Muerte', value='tab_causas'),
            dcc.Tab(label='🚻 Distribución por Sexo', value='tab_sexo'),
            dcc.Tab(label='👶🧓 Distribución por Edad', value='tab_edad'),
            dcc.Tab(label='🤖 Nota sobre IA', value='tab_ia')
        ],
        style={'fontWeight': 'bold', 'fontSize': '16px'}
    ),

    html.Div(id='tabs-content')
])

# ============================================================
# Callbacks: contenido dinámico de cada Tab
# ============================================================

from dash import Input, Output

@app.callback(Output('tabs-content', 'children'),
              Input('tabs', 'value'))
def render_tab_content(tab):

    if tab == 'tab_mapa':
        return html.Div([
            html.H2("Mapa Interactivo de Mortalidad por Departamento", style=estilo_titulo),
            dcc.Graph(figure=fig_mapa, style={'height': '80vh'}),
            dcc.Markdown(
                children="""
                💬 **Análisis:** El mapa muestra la distribución de muertes registradas por departamento durante 2019.  
                Los tonos más intensos indican mayor número de muertes, reflejando concentración poblacional y factores sociales.
                """,
                style={**estilo_nota, **{'backgroundColor': '#f7f9fc', 'border': '1px solid #cce5ff', 'color': '#003366'}}
            )
        ])

    elif tab == 'tab_tendencia':
        return html.Div([
            html.H2("Tendencia Mensual y Variación (%)", style=estilo_titulo),
            dcc.Graph(figure=fig_lineas),
            dcc.Markdown(
                children=nota_lineas,
                style={**estilo_nota, **{'backgroundColor': '#f7f7f7', 'border': '1px solid #ddd', 'color': '#222'}}
            ),

            html.H2("Top 5 Ciudades con Mayor Número de Homicidios", style=estilo_titulo),
            dcc.Graph(figure=fig_barras_violentas),
            dcc.Markdown(
                children=nota_violentas,
                style={**estilo_nota, **{'backgroundColor': '#fff5f5', 'border': '1px solid #e0b4b4', 'color': '#5a0000'}}
            ),

            html.H2("Ciudades con Menor Mortalidad", style=estilo_titulo),
            dcc.Graph(figure=fig_pie_baja),
            dcc.Markdown(
                children=nota_baja,
                style={**estilo_nota, **{'backgroundColor': '#f7faff', 'border': '1px solid #cce5ff', 'color': '#004085'}}
            )
        ])

    elif tab == 'tab_causas':
        return html.Div([
            html.H2("Principales Causas de Muerte", style=estilo_titulo),
            dcc.Graph(figure=fig_tabla_causas),
            dcc.Markdown(
                children=nota_causas,
                style={**estilo_nota, **{'backgroundColor': '#f5fcf7', 'border': '1px solid #b4e0b7', 'color': '#1d5d25'}}
            )
        ])

    elif tab == 'tab_sexo':
        return html.Div([
            html.H2("Muertes por Sexo y Departamento", style=estilo_titulo),
            dcc.Graph(figure=fig_apiladas_sexo),
            dcc.Markdown(
                children=nota_sexo,
                style={**estilo_nota, **{'backgroundColor': '#fefaf6', 'border': '1px solid #f2d7a0', 'color': '#8a5800'}}
            )
        ])

    elif tab == 'tab_edad':
        return html.Div([
            html.H2("Distribución de Muertes por Grupo Etario", style=estilo_titulo),
            dcc.Graph(figure=fig_hist_edad),
            dcc.Markdown(
                children=nota_edad,
                style={**estilo_nota, **{'backgroundColor': '#f8f9fa', 'border': '1px solid #dee2e6', 'color': '#212529'}}
            ),
            tabla_referencia,

            html.H2("Pirámide de Mortalidad por Sexo y Grupo Etario", style=estilo_titulo),
            dcc.Graph(figure=fig_piramide),
            dcc.Markdown(
                children=nota_piramide,
                style={**estilo_nota, **{'backgroundColor': '#f7f7f7', 'border': '1px solid #ddd', 'color': '#222'}}
            )
        ])

    elif tab == 'tab_ia':
        return html.Div([
            html.H2("Nota sobre el uso de Inteligencia Artificial", style=estilo_titulo),
            nota_ia
        ])

# ============================================================
# 6) Run
# ============================================================
if __name__ == "__main__":
    app.run(debug=True)
