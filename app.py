import requests 

url = "https://meteometrics.rlopez.org/all"

try:
	response = requests.get(url)
	response.raise_for_status()
	raw_data = response.json()
	print(raw_data)
except requests.exceptions.RequestException as e:
	print(f"Error en la petición: {e}")