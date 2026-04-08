import time
import schedule
import psycopg2
from pymodbus.client import ModbusTcpClient
from datetime import datetime
import config

def conectare_db():
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD
    )

def conectare_plc():
    client = ModbusTcpClient(
        config.MODBUS_IP,
        port=config.MODBUS_PORT,
        timeout=5
    )
    client.connect()
    return client

def citeste_holding_registers(client):
    """Citeste valorile analogice din PLC"""
    rezultate = {}
    
    if not config.HOLDING_REGISTERS:
        return rezultate
    
    # Gasim registrul minim si maxim
    reg_min = min(config.HOLDING_REGISTERS.values())
    reg_max = max(config.HOLDING_REGISTERS.values())
    count = reg_max - reg_min + 1
    
    result = client.read_holding_registers(
        reg_min, 
        count=count, 
        device_id=config.MODBUS_DEVICE_ID
    )
    
    if not result.isError():
        for nume, adresa in config.HOLDING_REGISTERS.items():
            index = adresa - reg_min
            rezultate[nume] = result.registers[index]
    else:
        print(f"Eroare citire HR: {result}")
    
    return rezultate

def citeste_digital_inputs(client):
    """Citeste intrarile digitale din PLC"""
    rezultate = {}
    
    if not config.DIGITAL_INPUTS:
        return rezultate
    
    reg_min = min(config.DIGITAL_INPUTS.values())
    reg_max = max(config.DIGITAL_INPUTS.values())
    count = reg_max - reg_min + 1
    
    result = client.read_discrete_inputs(
        reg_min,
        count=count,
        device_id=config.MODBUS_DEVICE_ID
    )
    
    if not result.isError():
        for nume, adresa in config.DIGITAL_INPUTS.items():
            index = adresa - reg_min
            rezultate[nume] = result.bits[index]
    else:
        print(f"Eroare citire DI: {result}")
    
    return rezultate

def citeste_coils(client):
    """Citeste starile digitale output din PLC"""
    rezultate = {}
    
    if not config.COILS:
        return rezultate
    
    reg_min = min(config.COILS.values())
    reg_max = max(config.COILS.values())
    count = reg_max - reg_min + 1
    
    result = client.read_coils(
        reg_min,
        count=count,
        device_id=config.MODBUS_DEVICE_ID
    )
    
    if not result.isError():
        for nume, adresa in config.COILS.items():
            index = adresa - reg_min
            rezultate[nume] = result.bits[index]
    else:
        print(f"Eroare citire Coils: {result}")
    
    return rezultate

def salveaza_sensor_readings(db, sensor_id, valoare):
    """Salveaza o citire in sensor_readings"""
    cur = db.cursor()
    cur.execute(
        """
        INSERT INTO sensor_readings (time, sensor_id, valoare)
        VALUES (%s, %s, %s)
        """,
        (datetime.now(), sensor_id, valoare)
    )
    db.commit()
    cur.close()

def get_sau_creeaza_sensor(db, nume, tip, unitate, controller_id=1):
    """Returneaza sensor_id, creaza senzorul daca nu exista"""
    cur = db.cursor()
    cur.execute(
        "SELECT id FROM sensors WHERE nume = %s",
        (nume,)
    )
    row = cur.fetchone()
    
    if row:
        cur.close()
        return row[0]
    
    # Cream senzorul
    cur.execute(
        """
        INSERT INTO sensors (nume, tip, unitate, controller_id)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (nume, tip, unitate, controller_id)
    )
    sensor_id = cur.fetchone()[0]
    db.commit()
    cur.close()
    print(f"Senzor nou creat: {nume} (id={sensor_id})")
    return sensor_id

def determina_tip_si_unitate(nume):
    """Determina tipul si unitatea unui senzor dupa nume"""
    nume_lower = nume.lower()
    
    if "temperatura" in nume_lower or "temp" in nume_lower:
        return "temperatura", "°C"
    elif "umiditate" in nume_lower or "umid" in nume_lower:
        return "umiditate", "%"
    elif "co2" in nume_lower:
        return "co2", "ppm"
    elif "lumina" in nume_lower or "par" in nume_lower or "light" in nume_lower:
        return "lumina", "lux"
    elif "ec" in nume_lower:
        return "ec", "mS/cm"
    elif "ph" in nume_lower:
        return "ph", "pH"
    elif "hour" in nume_lower or "ora" in nume_lower:
        return "configuratie", "h"
    else:
        return "general", ""

def colecteaza():
    """Functia principala de colectare - ruleaza la fiecare minut"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n[{timestamp}] Colectare date...")
    
    plc = None
    db = None
    
    try:
        # Conectare PLC
        plc = conectare_plc()
        
        # Conectare DB
        db = conectare_db()
        
        # Citire Holding Registers
        hr_values = citeste_holding_registers(plc)
        for nume, valoare in hr_values.items():
            tip, unitate = determina_tip_si_unitate(nume)
            sensor_id = get_sau_creeaza_sensor(db, nume, tip, unitate)
            salveaza_sensor_readings(db, sensor_id, float(valoare))
            print(f"  ✓ {nume} = {valoare} {unitate}")
        
        # Citire Digital Inputs
        di_values = citeste_digital_inputs(plc)
        for nume, valoare in di_values.items():
            sensor_id = get_sau_creeaza_sensor(db, nume, "digital_input", "bool")
            salveaza_sensor_readings(db, sensor_id, float(valoare))
            print(f"  ✓ {nume} = {valoare}")
        
        # Citire Coils
        coil_values = citeste_coils(plc)
        for nume, valoare in coil_values.items():
            sensor_id = get_sau_creeaza_sensor(db, nume, "coil", "bool")
            salveaza_sensor_readings(db, sensor_id, float(valoare))
            print(f"  ✓ {nume} = {valoare}")
        
        total = len(hr_values) + len(di_values) + len(coil_values)
        print(f"  → {total} valori salvate in DB")
        
    except Exception as e:
        print(f"  ✗ Eroare: {e}")
    
    finally:
        if plc:
            plc.close()
        if db:
            db.close()

# ================================
# PORNIRE COLLECTOR
# ================================
if __name__ == "__main__":
    print("=" * 50)
    print("GREENHUB COLLECTOR")
    print("=" * 50)
    print(f"PLC: {config.MODBUS_IP}:{config.MODBUS_PORT}")
    print(f"DB: {config.DB_HOST}:{config.DB_PORT}/{config.DB_NAME}")
    print(f"Interval: {config.INTERVAL_COLECTARE} secunde")
    print("=" * 50)
    
    # Prima colectare imediat
    colecteaza()
    
    # Apoi la fiecare X secunde
    schedule.every(config.INTERVAL_COLECTARE).seconds.do(colecteaza)
    
    print("\nColector pornit. Ctrl+C pentru oprire.")
    
    while True:
        schedule.run_pending()
        time.sleep(1)