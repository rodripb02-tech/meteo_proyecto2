from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


st.set_page_config(page_title="Dashboard meteorológico", layout="wide")
st.title("Dashboard meteorológico")

data_file = Path(__file__).with_name("meteo_data.csv")
if not data_file.exists():
	st.error("No se encuentra meteo_data.csv. Ejecuta primero app.py para generarlo.")
	st.stop()

df = pd.read_csv(data_file)
required_columns = {
	"city_name",
	"year",
	"month",
	"max",
	"unit",
	"monthly_average",
	"max_temperature_difference",
	"data_type",
}
missing_columns = required_columns.difference(df.columns)
if missing_columns:
	st.error(
		"El CSV no contiene todas las columnas requeridas. "
		"Vuelve a ejecutar app.py para actualizarlo."
	)
	st.stop()

numeric_columns = [
	"year",
	"month",
	"max",
	"monthly_average",
	"max_temperature_difference",
]
df[numeric_columns] = df[numeric_columns].apply(pd.to_numeric, errors="coerce")
df[numeric_columns] = df[numeric_columns].replace(-999, np.nan)
df["date"] = pd.NaT
valid_dates = df["year"].notna() & df["month"].between(1, 12)
df.loc[valid_dates, "date"] = pd.to_datetime(
	{
		"year": df.loc[valid_dates, "year"].astype(int),
		"month": df.loc[valid_dates, "month"].astype(int),
		"day": 1,
	},
	errors="coerce",
)

cities = sorted(df["city_name"].dropna().astype(str).unique())
if not cities:
	st.warning("No hay ciudades disponibles para mostrar.")
	st.stop()

selected_city = st.selectbox("Ciudad", cities)
city_data = df.loc[df["city_name"].astype(str).eq(selected_city)]
plot_data = city_data.dropna(subset=["date", "max"]).sort_values("date")

st.subheader(f"Evolución de la temperatura máxima: {selected_city}")
if plot_data.empty:
	st.info("No hay temperaturas máximas válidas para esta ciudad.")
else:
	type_colors = {
		"real": "#1f77b4",
		"estimated": "#ff7f0e",
		"estimado": "#ff7f0e",
	}
	line_chart = px.line(
		plot_data,
		x="date",
		y="max",
		color="data_type",
		markers=True,
		color_discrete_map=type_colors,
		labels={
			"date": "Mes",
			"max": "Temperatura máxima (°C)",
			"data_type": "Tipo de dato",
		},
	)

	trend_data = plot_data.dropna(subset=["year", "month", "max"]).copy()
	time_index = trend_data["year"] + (trend_data["month"] - 1) / 12
	if time_index.nunique() >= 2:
		slope, intercept = np.polyfit(
			time_index.to_numpy(dtype=float),
			trend_data["max"].to_numpy(dtype=float),
			1,
		)
		line_chart.add_trace(
			go.Scatter(
				x=trend_data["date"],
				y=slope * time_index + intercept,
				mode="lines",
				name="Tendencia lineal (datos reales y estimados)",
				line={"color": "#222222", "dash": "dash"},
			)
		)
	line_chart.update_layout(legend_title_text="Tipo de dato")
	st.plotly_chart(line_chart, use_container_width=True)

st.subheader("Anomalía de temperatura máxima")
anomaly_data = city_data.dropna(
	subset=["date", "max", "monthly_average", "max_temperature_difference"]
).sort_values("date")
if anomaly_data.empty:
	st.info("No hay datos suficientes para calcular anomalías.")
else:
	anomaly_colors = np.where(
		anomaly_data["max_temperature_difference"] >= 0, "#d62728", "#1f77b4"
	)
	custom_data = anomaly_data[
		["max", "monthly_average", "data_type"]
	].to_numpy()
	anomaly_chart = go.Figure(
		go.Bar(
			x=anomaly_data["date"],
			y=anomaly_data["max_temperature_difference"],
			marker_color=anomaly_colors,
			customdata=custom_data,
			hovertemplate=(
				"Mes: %{x|%Y-%m}<br>"
				"Máxima: %{customdata[0]:.2f} °C<br>"
				"Promedio histórico: %{customdata[1]:.2f} °C<br>"
				"Anomalía: %{y:.2f} °C<br>"
				"Tipo: %{customdata[2]}<extra></extra>"
			),
		)
	)
	anomaly_chart.add_hline(y=0, line_color="#333333", line_width=1)
	anomaly_chart.update_layout(
		xaxis_title="Mes",
		yaxis_title="Diferencia respecto al promedio histórico (°C)",
	)
	st.plotly_chart(anomaly_chart, use_container_width=True)

st.subheader("Datos meteorológicos")
search_text = st.text_input("Buscar texto en los datos")
table_data = df.drop(columns=["date"])
if search_text:
	matches = table_data.astype("string").apply(
		lambda column: column.str.contains(
			search_text, case=False, na=False, regex=False
		)
	)
	table_data = table_data.loc[matches.any(axis=1)]

st.dataframe(table_data, width="stretch", hide_index=True)
csv_data = table_data.to_csv(index=False).encode("utf-8-sig")
excel_buffer = BytesIO()
with pd.ExcelWriter(excel_buffer, engine="xlsxwriter") as writer:
	table_data.to_excel(writer, index=False, sheet_name="Datos")

csv_column, excel_column = st.columns(2)
csv_column.download_button(
	"Descargar CSV",
	data=csv_data,
	file_name="datos_meteorologicos.csv",
	mime="text/csv",
)
excel_column.download_button(
	"Descargar Excel",
	data=excel_buffer.getvalue(),
	file_name="datos_meteorologicos.xlsx",
	mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
