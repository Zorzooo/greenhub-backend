import time
import schedule
import psycopg2
import psycopg2.extras
from pymodbus.client import ModbusTcpClient
from datetime import datetime
import config

# =============================================
# SCALARE VALORI
# =============================================
# Multiply by 10 in Mervis → impartim la 10
# CO2, lumina → valoare directa
# bool → 0/1

SCALARE = {
    "temperatura": 10.0,
    "umiditate": 10.0,
    "co2": 1.0,
    "lumina": 1.0,
    "bool": 1.0,
    "int": 1.0,
    "time": 1.0,
}

def get_db():
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD
    )

def citeste_modbus():
    """Citeste toate registrele din PLC si returneaza valorile."""
    try:
        client = ModbusTcpClient(
            host=config.MODBUS_HOST,
            port=config.MODBUS_PORT
        )
        if not client.connect():
            print(f"[{datetime.now()}] EROARE: Nu ma pot conecta la PLC {config.MODBUS_HOST}:{config.MODBUS_PORT}")
            return None

        # Citim toate cele 78 de registre dintr-o singura cerere
        result = client.read_holding_registers(
            address=0,
            count=78,
            device_id=config.MODBUS_DEVICE_ID
        )
        client.close()

        if not hasattr(result, 'registers'):
            print(f"[{datetime.now()}] EROARE: Raspuns invalid de la PLC")
            return None

        return result.registers

    except Exception as e:
        print(f"[{datetime.now()}] EROARE Modbus: {e}")
        return None

def proceseaza_registre(registre):
    """Proceseaza registrele brute si returneaza dict cu valori scalate."""
    if not registre or len(registre) < 78:
        return None

    valori = {}

    for nume, info in config.REGISTRE.items():
        idx = info["index"]
        tip = info["tip"]

        if idx >= len(registre):
            continue

        valoare_bruta = registre[idx]

        # Scalare in functie de tip si sensor_tip
        sensor_tip = info.get("sensor_tip", "")

        if tip == "bool":
            valoare = bool(valoare_bruta)
        elif sensor_tip in ["temperatura", "umiditate"]:
            valoare = round(valoare_bruta / 10.0, 1)
        elif tip == "real":
            # CO2, lumina - valoare directa
            valoare = float(valoare_bruta)
        elif tip == "int":
            valoare = int(valoare_bruta)
        elif tip == "time":
            valoare = int(valoare_bruta)
        else:
            valoare = valoare_bruta

        valori[nume] = valoare

    return valori

def salveaza_senzori(valori, db):
    """Salveaza valorile senzorilor in baza de date."""
    cur = db.cursor()

    # Senzori mediu — temperature, umiditate, CO2, lumina
    senzori_de_salvat = [
        # M1N1 complet
        ("M1N1 Temperatura", "temperatura", "°C", valori.get("M1N1_temperatura")),
        ("M1N1 Umiditate", "umiditate", "%", valori.get("M1N1_umiditate")),
        ("M1N1 CO2", "co2", "ppm", valori.get("M1N1_co2")),
        ("M1N1 Lumina", "lumina", "lux", valori.get("M1N1_lumina")),
        # M14N3 complet
        ("M14N3 Temperatura", "temperatura", "°C", valori.get("M14N3_temperatura")),
        ("M14N3 Umiditate", "umiditate", "%", valori.get("M14N3_umiditate")),
        ("M14N3 CO2", "co2", "ppm", valori.get("M14N3_co2")),
        ("M14N3 Lumina", "lumina", "lux", valori.get("M14N3_lumina")),
        # M7N2 complet
        ("M7N2 Temperatura", "temperatura", "°C", valori.get("M7N2_temperatura")),
        ("M7N2 Umiditate", "umiditate", "%", valori.get("M7N2_umiditate")),
        ("M7N2 CO2", "co2", "ppm", valori.get("M7N2_co2")),
        ("M7N2 Lumina", "lumina", "lux", valori.get("M7N2_lumina")),
        # M9N7 complet
        ("M9N7 Temperatura", "temperatura", "°C", valori.get("M9N7_temperatura")),
        ("M9N7 Umiditate", "umiditate", "%", valori.get("M9N7_umiditate")),
        ("M9N7 CO2", "co2", "ppm", valori.get("M9N7_co2")),
        ("M9N7 Lumina", "lumina", "lux", valori.get("M9N7_lumina")),
        # Senzori simpli
        ("M2N4 Temperatura", "temperatura", "°C", valori.get("M2N4_temperatura")),
        ("M2N4 Umiditate", "umiditate", "%", valori.get("M2N4_umiditate")),
        ("M4N7 Temperatura", "temperatura", "°C", valori.get("M4N7_temperatura")),
        ("M4N7 Umiditate", "umiditate", "%", valori.get("M4N7_umiditate")),
        ("M10N3 Temperatura", "temperatura", "°C", valori.get("M10N3_temperatura")),
        ("M10N3 Umiditate", "umiditate", "%", valori.get("M10N3_umiditate")),
        ("Ambalare Temperatura", "temperatura", "°C", valori.get("ambalare_temperatura")),
        ("Ambalare Umiditate", "umiditate", "%", valori.get("ambalare_umiditate")),
    ]

    for nume, tip, unitate, valoare in senzori_de_salvat:
        if valoare is None:
            continue

        # Gasim sau cream senzorul in DB
        cur.execute("""
            SELECT id FROM sensors WHERE nume = %s LIMIT 1
        """, (nume,))
        sensor = cur.fetchone()

        if not sensor:
            cur.execute("""
                INSERT INTO sensors (nume, tip, unitate, activ)
                VALUES (%s, %s, %s, true)
                RETURNING id
            """, (nume, tip, unitate))
            sensor_id = cur.fetchone()[0]
        else:
            sensor_id = sensor[0]

        # Salvam citirea
        cur.execute("""
            INSERT INTO sensor_readings (sensor_id, valoare, time)
            VALUES (%s, %s, NOW())
        """, (sensor_id, valoare))

    db.commit()
    cur.close()

def salveaza_stare_echipamente(valori, db):
    """Salveaza starea pompelor, bazinelor si EV-urilor."""
    cur = db.cursor()

    # Pompe
    pompe = [
        ("Pompa Filtrare", "filtrare", valori.get("pompa_filtrare")),
        ("Pompa Recirculare", "recirculare", valori.get("pompa_recirculare")),
        ("Pompa Irigatie", "irigatie", valori.get("pompa_irigatie")),
    ]
    for nume, tip, stare in pompe:
        if stare is None:
            continue
        cur.execute("""
            UPDATE pumps SET stare_curenta = %s, updated_at = NOW()
            WHERE nume = %s
        """, (stare, nume))
        if cur.rowcount == 0:
            cur.execute("""
                INSERT INTO pumps (nume, tip, stare_curenta)
                VALUES (%s, %s, %s)
            """, (nume, tip, stare))

    # Electrovalve
    for i in range(1, 15):
        stare = valori.get(f"EV{i}")
        if stare is None:
            continue
        cur.execute("""
            UPDATE electrovalves SET stare_curenta = %s
            WHERE numar = %s
        """, (stare, i))

    # Stare mod auto/manual
    auto_scada = valori.get("auto_scada")
    manual_tablou = valori.get("manual_auto_tablou")
    if auto_scada is not None:
        cur.execute("""
            INSERT INTO setari (cheie, valoare, descriere)
            VALUES ('auto_scada', %s, 'Mod AUTO SCADA activ')
            ON CONFLICT (cheie) DO UPDATE SET valoare = %s, updated_at = NOW()
        """, (str(auto_scada), str(auto_scada)))

    db.commit()
    cur.close()

def verifica_alerte(valori, db):
    """Verifica depasiri de praguri si creeaza alerte."""
    cur = db.cursor()

    praguri = [
        ("M1N1_temperatura", "temperatura", 19, 28, "Temperatura M1N1"),
        ("M14N3_temperatura", "temperatura", 19, 28, "Temperatura M14N3"),
        ("M7N2_temperatura", "temperatura", 19, 28, "Temperatura M7N2"),
        ("M9N7_temperatura", "temperatura", 19, 28, "Temperatura M9N7"),
        ("M1N1_umiditate", "umiditate", 40, 70, "Umiditate M1N1"),
        ("M1N1_co2", "co2", 400, 1200, "CO2 M1N1"),
        ("TK2_preaplin", "preaplin", None, None, "Preaplin bazin drenaj TK2"),
        ("TK1_preaplin", "preaplin", None, None, "Preaplin bazin mixaj TK1"),
    ]

    for cheie, tip, min_val, max_val, descriere in praguri:
        valoare = valori.get(cheie)
        if valoare is None:
            continue

        alerta = None
        severitate = "yellow"

        if tip == "preaplin" and valoare == True:
            alerta = f"⚠️ PREAPLIN: {descriere}!"
            severitate = "red"
        elif min_val is not None and valoare < min_val:
            alerta = f"⬇️ {descriere} sub limita: {valoare} (min {min_val})"
            severitate = "red" if valoare < min_val * 0.9 else "yellow"
        elif max_val is not None and valoare > max_val:
            alerta = f"⬆️ {descriere} peste limita: {valoare} (max {max_val})"
            severitate = "red" if valoare > max_val * 1.1 else "yellow"

        if alerta:
            # Verificam sa nu duplicam alerta activa
            cur.execute("""
                SELECT id FROM alerts
                WHERE mesaj = %s AND rezolvat = false
                AND time > NOW() - INTERVAL '1 hour'
            """, (alerta,))
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO alerts (severitate, categorie, mesaj)
                    VALUES (%s, %s, %s)
                """, (severitate, tip, alerta))

    db.commit()
    cur.close()

def colecteaza():
    """Functia principala de colectare — ruleaza la fiecare minut."""
    print(f"[{datetime.now()}] Colectare date...")

    registre = citeste_modbus()
    if not registre:
        print(f"[{datetime.now()}] Colectare esuata — nu am date de la PLC")
        return

    valori = proceseaza_registre(registre)
    if not valori:
        print(f"[{datetime.now()}] Procesare esuata")
        return

    try:
        db = get_db()
        salveaza_senzori(valori, db)
        salveaza_stare_echipamente(valori, db)
        verifica_alerte(valori, db)
        db.close()

        # Afisam cateva valori cheie
        print(f"[{datetime.now()}] ✅ Date salvate:")
        print(f"  M1N1: {valori.get('M1N1_temperatura')}°C | {valori.get('M1N1_umiditate')}% | {valori.get('M1N1_co2')} ppm")
        print(f"  M7N2: {valori.get('M7N2_temperatura')}°C | {valori.get('M7N2_umiditate')}%")
        print(f"  Pompe: filtrare={valori.get('pompa_filtrare')} | recirculare={valori.get('pompa_recirculare')} | irigatie={valori.get('pompa_irigatie')}")
        print(f"  TK1 preaplin={valori.get('TK1_preaplin')} | TK2 mediu={valori.get('TK2_mediu')}")

    except Exception as e:
        print(f"[{datetime.now()}] EROARE DB: {e}")

if __name__ == "__main__":
    print("=" * 50)
    print("Greenhub Collector v2.0")
    print(f"PLC: {config.MODBUS_HOST}:{config.MODBUS_PORT} device_id={config.MODBUS_DEVICE_ID}")
    print(f"Interval colectare: {config.COLLECT_INTERVAL_SECONDS} secunde")
    print("=" * 50)

    # Prima colectare imediata
    colecteaza()

    # Apoi la fiecare minut
    schedule.every(config.COLLECT_INTERVAL_SECONDS).seconds.do(colecteaza)

    while True:
        schedule.run_pending()
        time.sleep(1)