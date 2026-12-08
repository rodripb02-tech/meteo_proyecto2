import pandas as pd
import requests

url = "https://meteometrics.rlopez.org/all"

try:
	response = requests.get(url)
	response.raise_for_status()
	raw_data = response.json()
	data = pd.json_normalize(
		raw_data,
		record_path=["location", "historical_data"],
		meta=[["location", "city_name"]],
	)
	data.columns = [column.rsplit(".", 1)[-1] for column in data.columns]
	data = data.loc[:, ~data.columns.duplicated()]
	data = data[["city_name", "year", "month", "max", "unit"]]

	initial_records = len(data)
	numeric_columns = [
		column for column in data.columns if column not in ("city_name", "unit")
	]

	# 1. Unifica el separador decimal en las columnas numéricas.
	data[numeric_columns] = data[numeric_columns].astype("string").replace(
		",", ".", regex=True
	)

	# 2-3. Convierte a números; los valores no válidos pasan a nulos.
	data[numeric_columns] = data[numeric_columns].apply(
		pd.to_numeric, errors="coerce"
	)

	# 4. Trata el valor centinela como dato ausente.
	data[numeric_columns] = data[numeric_columns].replace(-999.0, float("nan"))

	# 5. Conserva un registro por ciudad, año y mes.
	data = data.drop_duplicates(subset=["city_name", "year", "month"])

	# 6. Ordena cronológicamente antes de transformar las temperaturas.
	data = data.sort_values(["city_name", "year", "month"])

	# 7. Convierte a Celsius solo las temperaturas expresadas en Fahrenheit.
	fahrenheit = data["unit"].eq("F")
	data.loc[fahrenheit, "max"] = (data.loc[fahrenheit, "max"] - 32) * 5 / 9
	data.loc[fahrenheit, "unit"] = "C"

	removed_records = initial_records - len(data)
	with open("informe_limpieza.txt", "w", encoding="utf-8") as report:
		report.write(
			f"Registros iniciales: {initial_records}\n"
			f"Registros borrados: {removed_records}\n"
			f"Registros finales: {len(data)}\n"
		)

	print(data)
except requests.exceptions.RequestException as e:
	print(f"Error en la petición: {e}")