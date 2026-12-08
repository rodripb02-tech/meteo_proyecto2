from pathlib import Path

import pandas as pd
import requests

url = "https://meteometrics.rlopez.org/all"

try:
	response = requests.get(url)
	response.raise_for_status()
	raw_data = response.json()
	df = pd.json_normalize(
		raw_data,
		record_path=["location", "historical_data"],
		meta=[["location", "city_name"]],
	)
	df.columns = [column.rsplit(".", 1)[-1] for column in df.columns]
	df = df.loc[:, ~df.columns.duplicated()]
	df = df[["city_name", "year", "month", "max", "unit"]]

	initial_records = len(df)
	numeric_columns = [
		column for column in df.columns if column not in ("city_name", "unit")
	]

	# 1. Unifica el separador decimal en las columnas numéricas.
	df[numeric_columns] = df[numeric_columns].astype("string").replace(
		",", ".", regex=True
	)

	# 2-3. Convierte a números; los valores no válidos pasan a nulos.
	df[numeric_columns] = df[numeric_columns].apply(
		pd.to_numeric, errors="coerce"
	)

	# 4. Trata el valor centinela como dato ausente.
	df[numeric_columns] = df[numeric_columns].replace(-999.0, float("nan"))

	# 5. Conserva un registro por ciudad, año y mes.
	df = df.drop_duplicates(subset=["city_name", "year", "month"])

	# 6. Ordena cronológicamente antes de transformar las temperaturas.
	df = df.sort_values(["city_name", "year", "month"])

	# 7. Convierte a Celsius solo las temperaturas expresadas en Fahrenheit.
	fahrenheit = df["unit"].eq("F")
	df.loc[fahrenheit, "max"] = (df.loc[fahrenheit, "max"] - 32) * 5 / 9
	df.loc[fahrenheit, "unit"] = "C"

	removed_records = initial_records - len(df)
	with open("informe_limpieza.txt", "w", encoding="utf-8") as report:
		report.write(
			f"Registros iniciales: {initial_records}\n"
			f"Registros borrados: {removed_records}\n"
			f"Registros finales: {len(df)}\n"
		)

	# Marca los registros históricos antes de calcular los promedios.
	df["data_type"] = "real"
	group_columns = ["city_name", "month"]
	df["monthly_average"] = df.groupby(group_columns)["max"].transform("mean")
	df["max_temperature_difference"] = df["max"] - df["monthly_average"]

	# Solo los registros históricos válidos participan en las tendencias.
	valid_history = df.dropna(
		subset=["city_name", "year", "month", "max"]
	).loc[lambda rows: rows["month"].between(1, 12)].copy()
	valid_history = valid_history.sort_values(["city_name", "month", "year"])
	grouped_history = valid_history.groupby(group_columns)
	valid_history["year_centered"] = (
		valid_history["year"] - grouped_history["year"].transform("mean")
	)
	valid_history["max_centered"] = (
		valid_history["max"] - grouped_history["max"].transform("mean")
	)
	valid_history["slope_numerator"] = (
		valid_history["year_centered"] * valid_history["max_centered"]
	)
	valid_history["slope_denominator"] = valid_history["year_centered"] ** 2
	trends = valid_history.groupby(group_columns).agg(
		latest_year=("year", "max"),
		latest_max=("max", "last"),
		slope_numerator=("slope_numerator", "sum"),
		slope_denominator=("slope_denominator", "sum"),
	)
	trends["yearly_trend"] = (
		trends["slope_numerator"] / trends["slope_denominator"]
	).fillna(0)
	trends = trends.reset_index()

	# Crea diez años por ciudad y doce meses, después añade las tendencias.
	last_years = (
		df.dropna(subset=["city_name", "year"])
		.groupby("city_name", as_index=False)["year"]
		.max()
		.rename(columns={"year": "last_city_year"})
	)
	future_years = last_years.merge(
		pd.DataFrame({"year_offset": range(1, 11)}), how="cross"
	)
	future_years["year"] = (
		future_years["last_city_year"] + future_years["year_offset"]
	)
	future_months = future_years.merge(
		pd.DataFrame({"month": range(1, 13)}), how="cross"
	)
	estimated = future_months.merge(trends, on=group_columns, how="left")

	# Si falta historial para un mes, usa la última máxima válida de esa ciudad.
	city_fallback = (
		valid_history.sort_values(["city_name", "year", "month"])
		.groupby("city_name", as_index=False)
		.tail(1)[["city_name", "year", "max"]]
		.rename(columns={"year": "fallback_year", "max": "fallback_max"})
	)
	estimated = estimated.merge(city_fallback, on="city_name", how="left")
	estimated["latest_year"] = estimated["latest_year"].fillna(
		estimated["fallback_year"]
	)
	estimated["latest_max"] = estimated["latest_max"].fillna(
		estimated["fallback_max"]
	)
	estimated["yearly_trend"] = estimated["yearly_trend"].fillna(0)
	estimated = estimated.dropna(subset=["latest_year", "latest_max"])
	estimated["max"] = estimated["latest_max"] + estimated["yearly_trend"] * (
		estimated["year"] - estimated["latest_year"]
	)
	estimated["unit"] = "C"
	estimated["data_type"] = "estimado"

	# Los promedios se calculan solo con datos reales y se asignan a las previsiones.
	monthly_averages = (
		df.groupby(group_columns, as_index=False)["max"]
		.mean()
		.rename(columns={"max": "monthly_average"})
	)
	estimated = estimated.merge(monthly_averages, on=group_columns, how="left")
	estimated["max_temperature_difference"] = (
		estimated["max"] - estimated["monthly_average"]
	)
	estimated = estimated[df.columns]
	df = pd.concat([df, estimated], ignore_index=True)
	df = df.sort_values(["city_name", "year", "month", "data_type"])

	df.to_csv(Path(__file__).with_name("meteo_data.csv"), index=False)
	print(df)
except requests.exceptions.RequestException as e:
	print(f"Error en la petición: {e}")