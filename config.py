# =============================================
# CONFIGURARE GREENHUB
# =============================================

# Baza de date
DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "greenhub"
DB_USER = "greenhub"
DB_PASSWORD = "greenhub2024"

# PLC Modbus TCP
MODBUS_HOST = "192.168.8.20"
MODBUS_PORT = 503
MODBUS_DEVICE_ID = 9
MODBUS_TIMEOUT = 5
COLLECT_INTERVAL_SECONDS = 60

# =============================================
# MAPARE REGISTRE MODBUS
# Indexare de la 0 (registrul 1 din Mervis = index 0)
# =============================================

REGISTRE = {

    # ─── STARE POMPE SI BAZINE (indicatori digitali) ───
    "TK1_preaplin":             {"index": 0,  "tip": "bool", "descriere": "Preaplin bazin mixaj TK1"},
    "pompa_filtrare":           {"index": 1,  "tip": "bool", "descriere": "Pompa filtrare/drenaj pornita"},
    "pompa_recirculare":        {"index": 2,  "tip": "bool", "descriere": "Pompa recirculare pornita"},
    "pompa_irigatie":           {"index": 3,  "tip": "bool", "descriere": "Pompa irigatie principala pornita"},
    "manual_auto_tablou":       {"index": 6,  "tip": "bool", "descriere": "Cheie tablou: TRUE=AUTO, FALSE=Manual local"},
    "TK2_preaplin":             {"index": 7,  "tip": "bool", "descriere": "Preaplin bazin drenaj TK2"},
    "TK2_maxim":                {"index": 8,  "tip": "bool", "descriere": "Nivel maxim bazin drenaj TK2"},
    "TK2_mediu":                {"index": 9,  "tip": "bool", "descriere": "Nivel mediu bazin drenaj TK2"},
    "TK2_minim":                {"index": 10, "tip": "bool", "descriere": "Nivel minim bazin drenaj TK2"},

    # ─── SENZORI MEDIU COMPLET (T+U+CO2+Lumina) ───
    "M1N1_temperatura":         {"index": 11, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M1N1"},
    "M1N1_umiditate":           {"index": 12, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M1N1"},
    "M1N1_co2":                 {"index": 13, "tip": "real", "sensor_tip": "co2",         "descriere": "CO2 M1N1"},
    "M1N1_lumina":              {"index": 14, "tip": "real", "sensor_tip": "lumina",      "descriere": "Lumina M1N1"},

    "M14N3_lumina":             {"index": 15, "tip": "real", "sensor_tip": "lumina",      "descriere": "Lumina M14N3"},
    "M14N3_temperatura":        {"index": 16, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M14N3"},
    "M14N3_umiditate":          {"index": 17, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M14N3"},
    "M14N3_co2":                {"index": 18, "tip": "real", "sensor_tip": "co2",         "descriere": "CO2 M14N3"},

    "M7N2_lumina":              {"index": 19, "tip": "real", "sensor_tip": "lumina",      "descriere": "Lumina M7N2"},
    "M7N2_temperatura":         {"index": 20, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M7N2"},
    "M7N2_umiditate":           {"index": 21, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M7N2"},
    "M7N2_co2":                 {"index": 22, "tip": "real", "sensor_tip": "co2",         "descriere": "CO2 M7N2"},

    "M9N7_lumina":              {"index": 23, "tip": "real", "sensor_tip": "lumina",      "descriere": "Lumina M9N7"},
    "M9N7_temperatura":         {"index": 24, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M9N7"},
    "M9N7_umiditate":           {"index": 25, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M9N7"},
    "M9N7_co2":                 {"index": 26, "tip": "real", "sensor_tip": "co2",         "descriere": "CO2 M9N7"},

    # ─── SENZORI MEDIU SIMPLI (T+U) ───
    "M2N4_temperatura":         {"index": 27, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M2N4"},
    "ambalare_temperatura":     {"index": 28, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura ambalare"},
    "M4N7_temperatura":         {"index": 29, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M4N7"},
    "M10N3_temperatura":        {"index": 30, "tip": "real", "sensor_tip": "temperatura", "descriere": "Temperatura M10N3"},
    "M2N4_umiditate":           {"index": 31, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M2N4"},
    "M4N7_umiditate":           {"index": 32, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M4N7"},
    "M10N3_umiditate":          {"index": 33, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate M10N3"},
    "ambalare_umiditate":       {"index": 34, "tip": "real", "sensor_tip": "umiditate",   "descriere": "Umiditate ambalare"},

    # Adaugă la sfârșitul secțiunii REGISTRE din config.py
    "TK1_minim":    {"index": 78, "tip": "bool", "descriere": "Nivel minim TK1"},
    "TK1_maxim":    {"index": 79, "tip": "bool", "descriere": "Nivel maxim TK1"},
    "TK1_medium2":  {"index": 80, "tip": "bool", "descriere": "Nivel medium 2 TK1"},
    "TK1_medium1":  {"index": 81, "tip": "bool", "descriere": "Nivel medium 1 TK1"},
    
    # ─── CONTROL SCADA / AUTO ───
    "auto_scada":               {"index": 35, "tip": "bool", "descriere": "Mod AUTO SCADA"},

    # ─── ILUMINAT - COMENZI MANUALE ───
    "led1_manual":              {"index": 36, "tip": "bool", "descriere": "Comanda manuala LED 1"},
    "led2_manual":              {"index": 37, "tip": "bool", "descriere": "Comanda manuala LED 2"},
    "led3_manual":              {"index": 38, "tip": "bool", "descriere": "Comanda manuala LED 3"},
    "led5_manual":              {"index": 39, "tip": "bool", "descriere": "Comanda manuala LED 5"},
    "led4_manual":              {"index": 40, "tip": "bool", "descriere": "Comanda manuala LED 4"},

    # ─── ILUMINAT - ORE START/STOP ───
    "led2_ora_start":           {"index": 41, "tip": "int",  "descriere": "Ora start LED 2"},
    "led3_ora_start":           {"index": 42, "tip": "int",  "descriere": "Ora start LED 3"},
    "led4_ora_start":           {"index": 43, "tip": "int",  "descriere": "Ora start LED 4"},
    "led5_ora_start":           {"index": 44, "tip": "int",  "descriere": "Ora start LED 5"},
    "led2_ora_stop":            {"index": 45, "tip": "int",  "descriere": "Ora stop LED 2"},
    "led3_ora_stop":            {"index": 46, "tip": "int",  "descriere": "Ora stop LED 3"},
    "led4_ora_stop":            {"index": 47, "tip": "int",  "descriere": "Ora stop LED 4"},
    "led5_ora_stop":            {"index": 48, "tip": "int",  "descriere": "Ora stop LED 5"},
    "led1_ora_start":           {"index": 49, "tip": "int",  "descriere": "Ora start LED 1"},
    "led1_ora_stop":            {"index": 50, "tip": "int",  "descriere": "Ora stop LED 1"},

    # ─── ELECTROVALVE EV1-EV14 ───
    "EV1":                      {"index": 51, "tip": "bool", "descriere": "Electrovalva 1"},
    "EV2":                      {"index": 52, "tip": "bool", "descriere": "Electrovalva 2"},
    "EV3":                      {"index": 53, "tip": "bool", "descriere": "Electrovalva 3"},
    "EV4":                      {"index": 54, "tip": "bool", "descriere": "Electrovalva 4"},
    "EV5":                      {"index": 55, "tip": "bool", "descriere": "Electrovalva 5"},
    "EV6":                      {"index": 56, "tip": "bool", "descriere": "Electrovalva 6"},
    "EV7":                      {"index": 57, "tip": "bool", "descriere": "Electrovalva 7"},
    "EV8":                      {"index": 58, "tip": "bool", "descriere": "Electrovalva 8"},
    "EV9":                      {"index": 59, "tip": "bool", "descriere": "Electrovalva 9"},
    "EV10":                     {"index": 60, "tip": "bool", "descriere": "Electrovalva 10"},
    "EV11":                     {"index": 61, "tip": "bool", "descriere": "Electrovalva 11"},
    "EV12":                     {"index": 62, "tip": "bool", "descriere": "Electrovalva 12"},
    "EV13":                     {"index": 63, "tip": "bool", "descriere": "Electrovalva 13"},
    "EV14":                     {"index": 64, "tip": "bool", "descriere": "Electrovalva 14"},

    # ─── IRIGATIE ───
    "irigatie_start":           {"index": 65, "tip": "bool", "descriere": "Start irigatie"},
    "irigatie_timp_setat":      {"index": 66, "tip": "time", "descriere": "Timp irigatie setat"},
    "irigatie_time_left":       {"index": 67, "tip": "time", "descriere": "Timp ramas irigatie"},

    # ─── EMERGENCY ───
    "emergency_shutdown":       {"index": 68, "tip": "bool", "descriere": "Oprire urgenta"},

    # ─── FEEDBACK SI COMENZI FINALE ───
    "feedback_alimentare_TK1":  {"index": 72, "tip": "bool", "descriere": "Feedback alimentare TK1"},
    "comanda_umplere_TK1":      {"index": 73, "tip": "bool", "descriere": "Comanda umplere TK1"},
    "comanda_golire_TK2":       {"index": 74, "tip": "bool", "descriere": "Comanda golire TK2"},
    "comanda_recirculare":      {"index": 75, "tip": "bool", "descriere": "Comanda recirculare"},
    "recirculare_ora_stop":     {"index": 76, "tip": "int",  "descriere": "Ora oprire recirculare"},
    "recirculare_ora_start":    {"index": 77, "tip": "int",  "descriere": "Ora pornire recirculare"},
}

# =============================================
# GRUPURI LOGICE
# =============================================

SENZORI_MEDIU = [
    "M1N1_temperatura", "M1N1_umiditate", "M1N1_co2", "M1N1_lumina",
    "M14N3_temperatura", "M14N3_umiditate", "M14N3_co2", "M14N3_lumina",
    "M7N2_temperatura", "M7N2_umiditate", "M7N2_co2", "M7N2_lumina",
    "M9N7_temperatura", "M9N7_umiditate", "M9N7_co2", "M9N7_lumina",
    "M2N4_temperatura", "M2N4_umiditate",
    "M4N7_temperatura", "M4N7_umiditate",
    "M10N3_temperatura", "M10N3_umiditate",
    "ambalare_temperatura", "ambalare_umiditate",
]

STARE_POMPE = [
    "pompa_filtrare", "pompa_recirculare", "pompa_irigatie",
]

STARE_BAZINE = [
    "TK1_preaplin",
    "TK2_preaplin", "TK2_maxim", "TK2_mediu", "TK2_minim",
]

ELECTROVALVE = [f"EV{i}" for i in range(1, 15)]

ILUMINAT = {
    1: {"manual": "led1_manual", "ora_start": "led1_ora_start", "ora_stop": "led1_ora_stop"},
    2: {"manual": "led2_manual", "ora_start": "led2_ora_start", "ora_stop": "led2_ora_stop"},
    3: {"manual": "led3_manual", "ora_start": "led3_ora_start", "ora_stop": "led3_ora_stop"},
    4: {"manual": "led4_manual", "ora_start": "led4_ora_start", "ora_stop": "led4_ora_stop"},
    5: {"manual": "led5_manual", "ora_start": "led5_ora_start", "ora_stop": "led5_ora_stop"},
}