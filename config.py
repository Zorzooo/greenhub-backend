# ================================
# CONFIGURATIE GREENHUB
# ================================

# PLC / Modbus
MODBUS_IP = "192.168.8.20"
MODBUS_PORT = 503
MODBUS_DEVICE_ID = 9

# Baza de date
DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "greenhub"
DB_USER = "greenhub"
DB_PASSWORD = "greenhub2024"

# Frecventa colectare date (secunde)
INTERVAL_COLECTARE = 60

# ================================
# HARTA REGISTRE MODBUS
# ================================
# Aici definim ce registru Modbus 
# corespunde la ce senzor
# Le vom completa pe masura ce 
# mapezi variabilele in MERVIS IDE

HOLDING_REGISTERS = {
    # Iluminat - configurabile
    "lights_start_hour_led4": 5,
    "lights_start_hour_led5": 6,
    # Adauga aici pe masura ce mapezi in MERVIS:
    # "zona1_temperatura": 10,
    # "zona1_umiditate": 11,
    # "zona1_co2": 12,
    # "zona1_lumina": 13,
    # "ec_bazin_mixaj": 20,
    # "ph_bazin_mixaj": 21,
}

COILS = {
    # Electrovalve EV1-EV14
    # "ev1": 1,
    # "ev2": 2,
    # Pompe
    # "pompa_irigatie": 20,
    # "pompa_recirculare": 21,
    # "pompa_filtrare": 22,
    # "filling_pump": 23,
}

DIGITAL_INPUTS = {
    # Niveluri bazin mixaj
    # "mixaj_min": 1,
    # "mixaj_med1": 2,
    # "mixaj_med2": 3,
    # "mixaj_high": 4,
    # "mixaj_preaplin": 5,
    # Niveluri bazin drenaj
    # "drenaj_min": 6,
    # "drenaj_med": 7,
    # "drenaj_high": 8,
    # "drenaj_overflow": 9,
}