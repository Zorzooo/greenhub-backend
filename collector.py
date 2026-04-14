import time
import schedule
import psycopg2
import psycopg2.extras
from pymodbus.client import ModbusTcpClient
from datetime import datetime
import config

def get_db():
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD
    )

def citeste_modbus():
    try:
        client = ModbusTcpClient(host=config.MODBUS_HOST, port=config.MODBUS_PORT)
        if not client.connect():
            print(f"[{datetime.now()}] EROARE: Nu ma pot conecta la PLC")
            return None
        result = client.read_holding_registers(address=0, count=82, device_id=config.MODBUS_DEVICE_ID)
        client.close()
        if not hasattr(result, 'registers'):
            return None
        return result.registers
    except Exception as e:
        print(f"[{datetime.now()}] EROARE Modbus: {e}")
        return None

def proceseaza_registre(registre):
    if not registre or len(registre) < 78:
        return None
    valori = {}
    for nume, info in config.REGISTRE.items():
        idx = info["index"]
        tip = info["tip"]
        if idx >= len(registre):
            continue
        valoare_bruta = registre[idx]
        sensor_tip = info.get("sensor_tip", "")
        if tip == "bool":
            valoare = bool(valoare_bruta)
        elif sensor_tip in ["temperatura", "umiditate"]:
            valoare = round(valoare_bruta / 10.0, 1)
        elif tip == "real":
            valoare = float(valoare_bruta)
        elif tip in ["int", "time"]:
            valoare = int(valoare_bruta)
        else:
            valoare = valoare_bruta
        valori[nume] = valoare
    return valori

def get_sau_creeaza_sensor(cur, nume, tip, unitate):
    cur.execute("SELECT id FROM sensors WHERE nume = %s LIMIT 1", (nume,))
    sensor = cur.fetchone()
    if not sensor:
        cur.execute("""
            INSERT INTO sensors (nume, tip, unitate, activ)
            VALUES (%s, %s, %s, true) RETURNING id
        """, (nume, tip, unitate))
        return cur.fetchone()[0]
    return sensor[0]

def salveaza_in_sensor_readings(cur, sensor_id, valoare):
    cur.execute("""
        INSERT INTO sensor_readings (sensor_id, valoare, time)
        VALUES (%s, %s, NOW())
    """, (sensor_id, float(int(valoare)) if isinstance(valoare, bool) else float(valoare)))

def get_setari_alarme(db):
    cur = db.cursor()
    cur.execute("""
        SELECT cheie, valoare FROM setari
        WHERE cheie IN ('temp_min','temp_max','umid_min','umid_max',
                        'co2_max','ec_min','ec_max','ph_min','ph_max','tk1_gol_minute')
    """)
    rows = cur.fetchall()
    cur.close()
    return {r[0]: float(r[1]) for r in rows if r[1] is not None}

def creeaza_alerta(cur, severitate, categorie, mesaj):
    cur.execute("""
        SELECT id FROM alerts
        WHERE mesaj = %s AND rezolvat = false
        AND time > NOW() - INTERVAL '2 hours'
    """, (mesaj,))
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO alerts (severitate, categorie, mesaj)
            VALUES (%s, %s, %s)
        """, (severitate, categorie, mesaj))
        print(f"  🚨 ALERTĂ [{severitate}]: {mesaj}")

def salveaza_toate(valori, db):
    cur = db.cursor()

    # Senzori mediu
    for nume_db, cheie, tip, unitate in [
        ("M1N1 Temperatura",  "M1N1_temperatura",  "temperatura", "°C"),
        ("M1N1 Umiditate",    "M1N1_umiditate",    "umiditate",   "%"),
        ("M1N1 CO2",          "M1N1_co2",          "co2",         "ppm"),
        ("M1N1 Lumina",       "M1N1_lumina",       "lumina",      "lux"),
        ("M14N3 Temperatura", "M14N3_temperatura", "temperatura", "°C"),
        ("M14N3 Umiditate",   "M14N3_umiditate",   "umiditate",   "%"),
        ("M14N3 CO2",         "M14N3_co2",         "co2",         "ppm"),
        ("M14N3 Lumina",      "M14N3_lumina",      "lumina",      "lux"),
        ("M7N2 Temperatura",  "M7N2_temperatura",  "temperatura", "°C"),
        ("M7N2 Umiditate",    "M7N2_umiditate",    "umiditate",   "%"),
        ("M7N2 CO2",          "M7N2_co2",          "co2",         "ppm"),
        ("M7N2 Lumina",       "M7N2_lumina",       "lumina",      "lux"),
        ("M9N7 Temperatura",  "M9N7_temperatura",  "temperatura", "°C"),
        ("M9N7 Umiditate",    "M9N7_umiditate",    "umiditate",   "%"),
        ("M9N7 CO2",          "M9N7_co2",          "co2",         "ppm"),
        ("M9N7 Lumina",       "M9N7_lumina",       "lumina",      "lux"),
        ("M2N4 Temperatura",     "M2N4_temperatura",     "temperatura", "°C"),
        ("M2N4 Umiditate",       "M2N4_umiditate",       "umiditate",   "%"),
        ("M4N7 Temperatura",     "M4N7_temperatura",     "temperatura", "°C"),
        ("M4N7 Umiditate",       "M4N7_umiditate",       "umiditate",   "%"),
        ("M10N3 Temperatura",    "M10N3_temperatura",    "temperatura", "°C"),
        ("M10N3 Umiditate",      "M10N3_umiditate",      "umiditate",   "%"),
        ("Ambalare Temperatura", "ambalare_temperatura", "temperatura", "°C"),
        ("Ambalare Umiditate",   "ambalare_umiditate",   "umiditate",   "%"),
    ]:
        if cheie in valori and valori[cheie] is not None:
            sid = get_sau_creeaza_sensor(cur, nume_db, tip, unitate)
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    # Indicatori bool TK1
    for nume_db, cheie in [
        ("TK1 Preaplin", "TK1_preaplin"),
        ("TK1 Maxim",    "TK1_maxim"),
        ("TK1 Medium2",  "TK1_medium2"),
        ("TK1 Medium1",  "TK1_medium1"),
        ("TK1 Minim",    "TK1_minim"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, "bool", "")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    # Indicatori bool TK2
    for nume_db, cheie in [
        ("TK2 Preaplin", "TK2_preaplin"),
        ("TK2 Maxim",    "TK2_maxim"),
        ("TK2 Mediu",    "TK2_mediu"),
        ("TK2 Minim",    "TK2_minim"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, "bool", "")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    # Pompe
    for nume_db, cheie, pompa_tip in [
        ("Pompa Filtrare",    "pompa_filtrare",    "filtrare"),
        ("Pompa Recirculare", "pompa_recirculare", "recirculare"),
        ("Pompa Irigatie",    "pompa_irigatie",    "irigatie"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, "bool", "")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])
            cur.execute("UPDATE pumps SET stare_curenta = %s, updated_at = NOW() WHERE tip = %s",
                       (valori[cheie], pompa_tip))

    # Electrovalve
    for i in range(1, 15):
        cheie = f"EV{i}"
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, f"EV{i} Stare", "bool", "")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])
            cur.execute("UPDATE electrovalves SET stare_curenta = %s WHERE numar = %s",
                       (valori[cheie], i))

    # Mod auto/manual si alte bool-uri
    for nume_db, cheie in [
        ("Auto SCADA",              "auto_scada"),
        ("Manual Auto Tablou",      "manual_auto_tablou"),
        ("Feedback Alimentare TK1", "feedback_alimentare_TK1"),
        ("Emergency Shutdown",      "emergency_shutdown"),
        ("Irigatie Start",          "irigatie_start"),
        ("LED1 Manual",             "led1_manual"),
        ("LED2 Manual",             "led2_manual"),
        ("LED3 Manual",             "led3_manual"),
        ("LED4 Manual",             "led4_manual"),
        ("LED5 Manual",             "led5_manual"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, "bool", "")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    # Ore iluminat
    for nume_db, cheie in [
        ("LED1 Ora Start", "led1_ora_start"),
        ("LED1 Ora Stop",  "led1_ora_stop"),
        ("LED2 Ora Start", "led2_ora_start"),
        ("LED2 Ora Stop",  "led2_ora_stop"),
        ("LED3 Ora Start", "led3_ora_start"),
        ("LED3 Ora Stop",  "led3_ora_stop"),
        ("LED4 Ora Start", "led4_ora_start"),
        ("LED4 Ora Stop",  "led4_ora_stop"),
        ("LED5 Ora Start", "led5_ora_start"),
        ("LED5 Ora Stop",  "led5_ora_stop"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, "int", "ora")
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    # Irigatie si recirculare
    for nume_db, cheie, tip, unitate in [
        ("Irigatie Timp Setat",   "irigatie_timp_setat",   "int", "sec"),
        ("Irigatie Time Left",    "irigatie_time_left",    "int", "sec"),
        ("Recirculare Ora Start", "recirculare_ora_start", "int", "ora"),
        ("Recirculare Ora Stop",  "recirculare_ora_stop",  "int", "ora"),
    ]:
        if cheie in valori:
            sid = get_sau_creeaza_sensor(cur, nume_db, tip, unitate)
            salveaza_in_sensor_readings(cur, sid, valori[cheie])

    db.commit()
    cur.close()

def verifica_alerte_senzori(valori, db):
    cur = db.cursor()
    alarme = get_setari_alarme(db)

    temp_min = alarme.get('temp_min', 18)
    temp_max = alarme.get('temp_max', 28)
    umid_min = alarme.get('umid_min', 40)
    umid_max = alarme.get('umid_max', 80)
    co2_max  = alarme.get('co2_max', 1200)

    # Temperatura toate zonele
    for cheie, zona in [
        ("M1N1_temperatura",  "M1N1"),
        ("M14N3_temperatura", "M14N3"),
        ("M7N2_temperatura",  "M7N2"),
        ("M9N7_temperatura",  "M9N7"),
        ("M2N4_temperatura",  "M2N4"),
        ("M4N7_temperatura",  "M4N7"),
        ("M10N3_temperatura", "M10N3"),
        ("ambalare_temperatura", "Ambalare"),
    ]:
        val = valori.get(cheie)
        if val is not None:
            if val < temp_min:
                creeaza_alerta(cur, 'red', 'temperatura',
                    f'⬇️ Temperatura {zona} sub limită: {val}°C (min {temp_min}°C)')
            elif val > temp_max:
                creeaza_alerta(cur, 'red', 'temperatura',
                    f'⬆️ Temperatura {zona} peste limită: {val}°C (max {temp_max}°C)')

    # Umiditate toate zonele
    for cheie, zona in [
        ("M1N1_umiditate",  "M1N1"),
        ("M14N3_umiditate", "M14N3"),
        ("M7N2_umiditate",  "M7N2"),
        ("M9N7_umiditate",  "M9N7"),
        ("M2N4_umiditate",  "M2N4"),
        ("M4N7_umiditate",  "M4N7"),
        ("M10N3_umiditate", "M10N3"),
        ("ambalare_umiditate", "Ambalare"),
    ]:
        val = valori.get(cheie)
        if val is not None:
            if val < umid_min:
                creeaza_alerta(cur, 'yellow', 'umiditate',
                    f'⬇️ Umiditate {zona} sub limită: {val}% (min {umid_min}%)')
            elif val > umid_max:
                creeaza_alerta(cur, 'yellow', 'umiditate',
                    f'⬆️ Umiditate {zona} peste limită: {val}% (max {umid_max}%)')

    # CO2
    for cheie, zona in [
        ("M1N1_co2", "M1N1"), ("M14N3_co2", "M14N3"),
        ("M7N2_co2", "M7N2"), ("M9N7_co2",  "M9N7"),
    ]:
        val = valori.get(cheie)
        if val is not None and val > co2_max:
            creeaza_alerta(cur, 'yellow', 'co2',
                f'⬆️ CO2 {zona} ridicat: {val} ppm (max {co2_max})')

    # Preaplin bazine
    if valori.get('TK1_preaplin'):
        creeaza_alerta(cur, 'red', 'bazin', '🚨 PREAPLIN Bazin Mixaj TK1!')
    if valori.get('TK2_preaplin'):
        creeaza_alerta(cur, 'red', 'bazin', '🚨 PREAPLIN Bazin Drenaj TK2!')

    # TK1 gol — toate nivelurile False
    if (valori.get('TK1_minim') == False and
        valori.get('TK1_medium1') == False and
        valori.get('TK1_medium2') == False and
        valori.get('TK1_maxim') == False):
        creeaza_alerta(cur, 'red', 'bazin', '⬇️ Bazin Mixaj TK1 GOL! Nivel sub minim.')

    # Emergency
    if valori.get('emergency_shutdown'):
        creeaza_alerta(cur, 'red', 'sistem', '🚨 EMERGENCY SHUTDOWN activ!')

    db.commit()
    cur.close()

def verifica_alerte_loturi(db):
    cur = db.cursor()
    print(f"[{datetime.now()}] Verificare alerte loturi...")

    cur.execute("""
        SELECT
            pl.id, pl.lot_code, s.nume as specie,
            gp.nume as faza,
            gp.durata_zile,
            COALESCE(gp.notificare_cu_zile_inainte, 1) as notif_zile,
            EXTRACT(DAY FROM NOW() - pl.data_faza_start)::INTEGER as zile_in_faza
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        WHERE pl.status = 'activ'
        AND gp.durata_zile IS NOT NULL
        AND gp.durata_zile > 0
    """)
    loturi = cur.fetchall()

    for lot in loturi:
        lot_id, lot_code, specie, faza, durata_zile, notif_zile, zile_in_faza = lot
        zile_in_faza = zile_in_faza or 0

        if zile_in_faza > durata_zile:
            zile_depasit = zile_in_faza - durata_zile
            creeaza_alerta(cur, 'red', 'productie',
                f'⏰ Lot {lot_code} ({specie}) — faza "{faza}" depășită cu {zile_depasit} zile! Schimbă faza.')
        elif zile_in_faza >= durata_zile - notif_zile:
            zile_ramase = durata_zile - zile_in_faza
            creeaza_alerta(cur, 'yellow', 'productie',
                f'⚠️ Lot {lot_code} ({specie}) — faza "{faza}" expiră în {zile_ramase} zi(le). Pregătește transferul.')

    db.commit()
    cur.close()
    print(f"[{datetime.now()}] ✅ {len(loturi)} loturi verificate")

def colecteaza():
    print(f"[{datetime.now()}] Colectare date...")
    registre = citeste_modbus()
    if not registre:
        print(f"[{datetime.now()}] Colectare eșuată")
        return

    valori = proceseaza_registre(registre)
    if not valori:
        return

    try:
        db = get_db()
        salveaza_toate(valori, db)
        verifica_alerte_senzori(valori, db)
        db.close()

        print(f"[{datetime.now()}] ✅ Salvat:")
        print(f"  M1N1: {valori.get('M1N1_temperatura')}°C | {valori.get('M1N1_umiditate')}% | {valori.get('M1N1_co2')} ppm")
        print(f"  TK1: preaplin={valori.get('TK1_preaplin')} maxim={valori.get('TK1_maxim')} med2={valori.get('TK1_medium2')} med1={valori.get('TK1_medium1')} min={valori.get('TK1_minim')}")
        print(f"  TK2: preaplin={valori.get('TK2_preaplin')} maxim={valori.get('TK2_maxim')} mediu={valori.get('TK2_mediu')} minim={valori.get('TK2_minim')}")
        print(f"  Pompe: filtrare={valori.get('pompa_filtrare')} | recirculare={valori.get('pompa_recirculare')} | irigatie={valori.get('pompa_irigatie')}")
        print(f"  Auto SCADA={valori.get('auto_scada')} | Manual tablou={valori.get('manual_auto_tablou')}")
        print(f"  LED1: {valori.get('led1_ora_start')}:00 - {valori.get('led1_ora_stop')}:00")
        print(f"  EV1={valori.get('EV1')} EV2={valori.get('EV2')} EV14={valori.get('EV14')}")
    except Exception as e:
        print(f"[{datetime.now()}] EROARE DB: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    print("=" * 50)
    print("Greenhub Collector v4.0")
    print(f"PLC: {config.MODBUS_HOST}:{config.MODBUS_PORT} device_id={config.MODBUS_DEVICE_ID}")
    print(f"Interval senzori: {config.COLLECT_INTERVAL_SECONDS}s | Loturi: 6x/zi")
    print("=" * 50)

    colecteaza()
    verifica_alerte_loturi(get_db())

    schedule.every(config.COLLECT_INTERVAL_SECONDS).seconds.do(colecteaza)

    for ora in ['06:00', '09:00', '12:00', '15:00', '18:00', '21:00']:
        schedule.every().day.at(ora).do(lambda: verifica_alerte_loturi(get_db()))

    while True:
        schedule.run_pending()
        time.sleep(1)