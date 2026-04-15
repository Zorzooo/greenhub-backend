from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from datetime import timedelta
from fastapi import Request
import hashlib
import psycopg2
import psycopg2.extras
import anthropic
import os
import shutil
import uuid
from datetime import datetime, timedelta
import config
from pymodbus.client import ModbusTcpClient as ModbusClient
import config as plc_config

app = FastAPI(title="Greenhub API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("images", exist_ok=True)
app.mount("/images", StaticFiles(directory="images"), name="images")

def get_db():
    return psycopg2.connect(
        host=config.DB_HOST,
        port=config.DB_PORT,
        dbname=config.DB_NAME,
        user=config.DB_USER,
        password=config.DB_PASSWORD
    )
# =============================================
# AUTH CONFIG
# =============================================
SECRET_KEY = "greenhub-ultragreens-secret-2026-vlad"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 8

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def create_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Neautentificat")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        rol = payload.get("rol")
        user_id = payload.get("user_id")
        if not username:
            raise HTTPException(status_code=401, detail="Token invalid")
        return {"username": username, "rol": rol, "user_id": user_id}
    except JWTError:
        raise HTTPException(status_code=401, detail="Token expirat sau invalid")

def require_admin(user = Depends(get_current_user)):
    if user["rol"] != "super_admin":
        raise HTTPException(status_code=403, detail="Acces interzis")
    return user

def require_operator(user = Depends(get_current_user)):
    if user["rol"] not in ["super_admin", "operator"]:
        raise HTTPException(status_code=403, detail="Acces interzis — doar operatori")
    return user

def log_actiune(db, user_id: int, username: str, actiune: str, detalii: str = "", ip: str = ""):
    cur = db.cursor()
    cur.execute("""
        INSERT INTO access_log (user_id, username, actiune, detalii, ip)
        VALUES (%s, %s, %s, %s, %s)
    """, (user_id, username, actiune, detalii, ip))
    db.commit()
    cur.close()
        
# =============================================
# MODBUS WRITE — la nivel de modul, nu in functie!
# =============================================

def scrie_modbus(index: int, valoare):
    try:
        client = ModbusClient(host=plc_config.MODBUS_HOST, port=plc_config.MODBUS_PORT)
        client.connect()
        client.write_register(
            address=index,
            value=int(valoare),
            device_id=plc_config.MODBUS_DEVICE_ID
        )
        client.close()
        return True
    except Exception as e:
        print(f"Eroare Modbus write: {e}")
        return False

@app.get("/")
def root():
    return {"status": "Greenhub API rulează", "version": "2.0"}

@app.get("/api/senzori")
def get_senzori():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, nume, tip, unitate, activ FROM sensors ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "nume": r[1], "tip": r[2], "unitate": r[3], "activ": r[4]} for r in rows]

@app.get("/api/date/live")
def get_date_live():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT DISTINCT ON (s.id)
            s.id, s.nume, s.tip, s.unitate, sr.valoare, sr.time
        FROM sensors s
        JOIN sensor_readings sr ON sr.sensor_id = s.id
        ORDER BY s.id, sr.time DESC
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"sensor_id": r[0], "nume": r[1], "tip": r[2], "unitate": r[3], "valoare": r[4], "time": r[5]} for r in rows]

@app.get("/api/date/istoric/{sensor_id}")
def get_istoric(sensor_id: int, ore: int = 24):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT sr.time, sr.valoare FROM sensor_readings sr
        WHERE sr.sensor_id = %s AND sr.time > NOW() - INTERVAL '%s hours'
        ORDER BY sr.time ASC
    """, (sensor_id, ore))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"time": r[0], "valoare": r[1]} for r in rows]

@app.get("/api/setari")
def get_setari():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT cheie, valoare, descriere FROM setari ORDER BY cheie")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return {r[0]: {"valoare": r[1], "descriere": r[2]} for r in rows}

@app.put("/api/setari/{cheie}")
def update_setare(cheie: str, body: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE setari SET valoare = %s, updated_at = NOW() WHERE cheie = %s", (body["valoare"], cheie))
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.get("/api/iluminat")
def get_iluminat():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, nume, module_start, module_end, ora_start, ora_stop, manual_override, stare_manuala FROM lighting_groups ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "nume": r[1], "module_start": r[2], "module_end": r[3], "ora_start": str(r[4]), "ora_stop": str(r[5]), "manual_override": r[6], "stare_manuala": r[7]} for r in rows]

@app.put("/api/iluminat/{grup_id}")
def update_iluminat(grup_id: int, body: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        UPDATE lighting_groups SET ora_start = %s, ora_stop = %s, manual_override = %s, stare_manuala = %s
        WHERE id = %s
    """, (body.get("ora_start"), body.get("ora_stop"), body.get("manual_override"), body.get("stare_manuala"), grup_id))
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.get("/api/alerte")
def get_alerte(limit: int = 50):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, time, severitate, categorie, mesaj, rezolvat
        FROM alerts ORDER BY time DESC LIMIT %s
    """, (limit,))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "time": r[1], "severitate": r[2],
             "categorie": r[3], "mesaj": r[4], "rezolvat": r[5]} for r in rows]
             
@app.put("/api/alerte/{alert_id}/rezolva")
def rezolva_alerta(alert_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE alerts SET rezolvat = true, rezolvat_la = NOW() WHERE id = %s", (alert_id,))
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.get("/api/pompe")
def get_pompe():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, nume, tip, stare_curenta, mod FROM pumps ORDER BY id")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "nume": r[1], "tip": r[2], "stare_curenta": r[3], "mod": r[4]} for r in rows]

@app.get("/api/electrovalve")
def get_electrovalve():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT e.id, e.numar, e.stare_curenta, m.nume as modul
        FROM electrovalves e JOIN modules m ON m.id = e.module_id ORDER BY e.numar
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "numar": r[1], "stare_curenta": r[2], "modul": r[3]} for r in rows]

@app.post("/api/ev/on")
def ev_on(body: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE electrovalves SET stare_curenta = true WHERE id = %s", (body["ev_id"],))
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.post("/api/ev/close_all")
def ev_close_all():
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE electrovalves SET stare_curenta = false")
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

# =============================================
# AUTH ENDPOINTS
# =============================================

@app.post("/api/auth/login")
async def login(body: dict, request: Request):
    username = body.get("username", "").strip()
    password = body.get("password", "")
    ip = request.client.host

    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, username, password_hash, rol, nume_complet, activ
        FROM users WHERE username = %s
    """, (username,))
    user = cur.fetchone()

    if not user or not user[5]:
        cur.execute("""
            INSERT INTO access_log (username, actiune, detalii, ip)
            VALUES (%s, %s, %s, %s)
        """, (username, "login_failed", "Utilizator inexistent sau inactiv", ip))
        db.commit()
        cur.close()
        db.close()
        raise HTTPException(status_code=401, detail="Username sau parolă greșite")

    if not verify_password(password, user[2]):
        cur.execute("""
            INSERT INTO access_log (user_id, username, actiune, detalii, ip)
            VALUES (%s, %s, %s, %s, %s)
        """, (user[0], username, "login_failed", "Parolă greșită", ip))
        db.commit()
        cur.close()
        db.close()
        raise HTTPException(status_code=401, detail="Username sau parolă greșite")

    token = create_token({
        "sub": user[1],
        "rol": user[3],
        "user_id": user[0],
        "nume": user[4]
    })

    cur.execute("""
        UPDATE users SET ultima_conectare = NOW() WHERE id = %s
    """, (user[0],))
    cur.execute("""
        INSERT INTO access_log (user_id, username, actiune, detalii, ip)
        VALUES (%s, %s, %s, %s, %s)
    """, (user[0], username, "login", f"Login reușit — rol: {user[3]}", ip))
    db.commit()
    cur.close()
    db.close()

    return {
        "token": token,
        "username": user[1],
        "rol": user[3],
        "nume": user[4]
    }

@app.post("/api/auth/logout")
async def logout(request: Request, user = Depends(get_current_user)):
    ip = request.client.host
    db = get_db()
    log_actiune(db, user["user_id"], user["username"], "logout", "", ip)
    db.close()
    return {"status": "ok"}

@app.get("/api/auth/me")
def get_me(user = Depends(get_current_user)):
    return user

# =============================================
# USER MANAGEMENT — doar super_admin
# =============================================

@app.get("/api/users")
def get_users(user = Depends(require_admin)):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, username, rol, nume_complet, email, activ,
               creat_la, ultima_conectare
        FROM users ORDER BY creat_la DESC
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "username": r[1], "rol": r[2], "nume_complet": r[3],
             "email": r[4], "activ": r[5], "creat_la": r[6],
             "ultima_conectare": r[7]} for r in rows]

@app.post("/api/users")
def create_user(body: dict, user = Depends(require_admin)):
    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            INSERT INTO users (username, password_hash, rol, nume_complet, email, created_by)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
        """, (body["username"], hash_password(body["password"]),
              body.get("rol", "operator"), body.get("nume_complet"),
              body.get("email"), user["username"]))
        new_id = cur.fetchone()[0]
        log_actiune(db, user["user_id"], user["username"], "creare_user",
                   f"Creat user: {body['username']} cu rol: {body.get('rol')}")
        db.commit()
        cur.close()
        db.close()
        return {"status": "ok", "id": new_id}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Username existent: {str(e)}")

@app.put("/api/users/{user_id}")
def update_user(user_id: int, body: dict, user = Depends(require_admin)):
    db = get_db()
    cur = db.cursor()
    if body.get("password"):
        cur.execute("""
            UPDATE users SET rol = %s, nume_complet = %s, email = %s,
                           activ = %s, password_hash = %s
            WHERE id = %s
        """, (body.get("rol"), body.get("nume_complet"), body.get("email"),
              body.get("activ", True), hash_password(body["password"]), user_id))
    else:
        cur.execute("""
            UPDATE users SET rol = %s, nume_complet = %s, email = %s, activ = %s
            WHERE id = %s
        """, (body.get("rol"), body.get("nume_complet"), body.get("email"),
              body.get("activ", True), user_id))
    log_actiune(db, user["user_id"], user["username"], "modificare_user",
               f"Modificat user ID: {user_id}")
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.get("/api/access-log")
def get_access_log(limit: int = 100, user = Depends(require_admin)):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, username, actiune, detalii, ip, time
        FROM access_log ORDER BY time DESC LIMIT %s
    """, (limit,))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "username": r[1], "actiune": r[2],
             "detalii": r[3], "ip": r[4], "time": r[5]} for r in rows]

# =============================================
# CHAT SI JURNAL
# =============================================

@app.get("/api/chat/istoric")
def get_chat_istoric():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, time, rol, mesaj, operator FROM chat_history ORDER BY time DESC LIMIT 100")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "time": r[1], "rol": r[2], "mesaj": r[3], "operator": r[4]} for r in rows]

@app.post("/api/chat")
def chat(body: dict):
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
        mesaj = body.get("mesaj", "")
        context = body.get("context", "")
        db = get_db()
        cur = db.cursor()

        cur.execute("SELECT rol, mesaj FROM chat_history ORDER BY time DESC LIMIT 10")
        istoric = cur.fetchall()
        istoric_text = "\n".join([f"{r[0]}: {r[1]}" for r in reversed(istoric)])

        cur.execute("""
            SELECT problema, cauza_identificata, solutia_aplicata, rezultat
            FROM resolved_cases ORDER BY time DESC LIMIT 5
        """)
        cazuri = cur.fetchall()
        cazuri_text = ""
        if cazuri:
            cazuri_text = "\nCazuri rezolvate recent in aceasta fabrica:\n"
            for c in cazuri:
                cazuri_text += f"- Problema: {c[0]} | Cauza: {c[1]} | Solutie: {c[2]}\n"

        cur.execute("SELECT nume, pasi FROM procedures LIMIT 5")
        proc = cur.fetchall()
        proc_text = ""
        if proc:
            proc_text = "\nProceduri standard disponibile:\n"
            for p in proc:
                proc_text += f"- {p[0]}\n"

        cur.execute("""
            SELECT titlu, descriere, actiune_luata, rezultat
            FROM operator_logs ORDER BY time DESC LIMIT 3
        """)
        logs = cur.fetchall()
        logs_text = ""
        if logs:
            logs_text = "\nObservatii recente operator:\n"
            for l in logs:
                logs_text += f"- {l[0]}: {l[1]} | Actiune: {l[2]}\n"

        cur.execute("INSERT INTO chat_history (rol, mesaj) VALUES (%s, %s)", ("user", mesaj))
        db.commit()

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1000,
            system=f"""Esti un expert in vertical farming si hidroponica cu 20 ani experienta.
Fabrica: Greenhub Ploiesti
Sistem: Ebb & Flow hidroponica, 14 module x 7 etaje, 98 tavi
Capacitate per tava: 110 tavi alveolare x 20 plante = 2200 plante maxim
Date actuale din fabrica: {context}
{cazuri_text}{proc_text}{logs_text}
Istoricul conversatiilor recente:
{istoric_text}
Raspunde in romana, concis si practic. Daca e o problema, spune exact ce trebuie facut.""",
            messages=[{"role": "user", "content": mesaj}]
        )

        raspuns = message.content[0].text
        cur.execute("INSERT INTO chat_history (rol, mesaj) VALUES (%s, %s)", ("ai", raspuns))
        db.commit()
        cur.close()
        db.close()
        return {"raspuns": raspuns}
    except Exception as e:
        return {"raspuns": f"Eroare AI: {str(e)}"}

# =============================================
# JURNAL OPERATOR
# =============================================

@app.get("/api/jurnal")
def get_jurnal():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, time, tip, titlu, descriere, actiune_luata,
               rezultat, operator, ai_feedback, rezolvat, alert_id
        FROM operator_logs ORDER BY time DESC LIMIT 100
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "time": r[1], "tip": r[2], "titlu": r[3],
             "descriere": r[4], "actiune_luata": r[5], "rezultat": r[6],
             "operator": r[7], "ai_feedback": r[8], "rezolvat": r[9],
             "alert_id": r[10]} for r in rows]

@app.post("/api/jurnal")
def add_jurnal(body: dict):
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
        db = get_db()
        cur = db.cursor()

        cur.execute("""
            SELECT DISTINCT ON (s.id) s.nume, sr.valoare, s.unitate
            FROM sensors s JOIN sensor_readings sr ON sr.sensor_id = s.id
            ORDER BY s.id, sr.time DESC
        """)
        senzori = cur.fetchall()
        snapshot = {r[0]: {"valoare": r[1], "unitate": r[2]} for r in senzori}

        ai_feedback = None
        try:
            context_senzori = ", ".join([f"{k}: {v['valoare']} {v['unitate']}" for k, v in snapshot.items()])
            msg = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=500,
                system="""Esti un expert in vertical farming. Analizeaza observatia operatorului
si da un feedback scurt si practic in romana. Confirma daca actiunea e corecta sau sugereaza imbunatatiri.""",
                messages=[{"role": "user", "content":
                    f"Observatie: {body.get('titlu')}\n"
                    f"Descriere: {body.get('descriere')}\n"
                    f"Actiune luata: {body.get('actiune_luata')}\n"
                    f"Rezultat: {body.get('rezultat')}\n"
                    f"Date senzori acum: {context_senzori}"
                }]
            )
            ai_feedback = msg.content[0].text
        except:
            ai_feedback = "AI feedback indisponibil momentan."

        cur.execute("""
            INSERT INTO operator_logs
            (installation_id, tip, titlu, descriere, actiune_luata, rezultat,
             operator, sensor_snapshot, ai_feedback, alert_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            1, body.get("tip", "observatie"), body.get("titlu"),
            body.get("descriere"), body.get("actiune_luata"), body.get("rezultat"),
            body.get("operator", "operator"),
            psycopg2.extras.Json(snapshot) if snapshot else None,
            ai_feedback, body.get("alert_id")
        ))
        new_id = cur.fetchone()[0]
        db.commit()
        cur.close()
        db.close()
        return {"status": "ok", "id": new_id, "ai_feedback": ai_feedback}
    except Exception as e:
        return {"status": "error", "mesaj": str(e)}

@app.put("/api/jurnal/{log_id}/rezolva")
def rezolva_jurnal(log_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE operator_logs SET rezolvat = true WHERE id = %s", (log_id,))
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.post("/api/jurnal/din-chat")
def jurnal_din_chat(body: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        INSERT INTO operator_logs
        (installation_id, tip, titlu, descriere, actiune_luata, ai_feedback, operator)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        1, "din_chat",
        body.get("titlu", "Salvat din chat"),
        body.get("intrebare"),
        None,
        body.get("raspuns_ai"),
        body.get("operator", "operator")
    ))
    new_id = cur.fetchone()[0]
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "id": new_id}

    # =============================================
# RAPOARTE PRODUCTIE
# =============================================

@app.get("/api/rapoarte/sumar")
def raport_sumar():
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN nr_loturi_active > 0 THEN 1 ELSE 0 END) as ocupate,
            SUM(CASE WHEN nr_loturi_active = 0 THEN 1 ELSE 0 END) as libere
        FROM hala_status
    """)
    hala = cur.fetchone()

    cur.execute("""
        SELECT pl.id, pl.lot_code, s.nume as specie, gp.nume as faza,
               pl.total_tavi, pl.note,
               EXTRACT(DAY FROM NOW() - pl.data_faza_start)::INTEGER as zile_in_faza,
               gp.durata_zile, pl.data_faza_end_estimat
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        WHERE pl.status = 'activ'
        ORDER BY pl.data_creare DESC
    """)
    loturi = cur.fetchall()

    cur.close()
    db.close()

    return {
        "hala": {
            "total_pozitii": hala[0],
            "pozitii_ocupate": hala[1],
            "pozitii_libere": hala[2],
        },
        "loturi_active": [{
            "id": r[0], "lot_code": r[1], "specie": r[2], "faza": r[3],
            "total_tavi": r[4], "note": r[5],
            "zile_in_faza": r[6] or 0, "durata_zile": r[7] or 0,
            "data_end_estimat": r[8]
        } for r in loturi]
    }

@app.get("/api/rapoarte/saptamana")
def raport_saptamana(start: str, end: str):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT hr.id, pl.lot_code, s.nume as specie,
               hr.plante_bune, hr.plante_pierderi,
               hr.greutate_totala_kg, hr.calitate_generala, hr.data_recoltare
        FROM harvest_records hr
        JOIN production_lots pl ON pl.id = hr.lot_id
        JOIN species s ON s.id = pl.species_id
        WHERE hr.data_recoltare::date BETWEEN %s AND %s
        ORDER BY hr.data_recoltare DESC
    """, (start, end))
    recolte = cur.fetchall()

    cur.execute("""
        SELECT pl.id, pl.lot_code, s.nume as specie,
               pl.total_tavi, pl.data_creare
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        WHERE pl.data_creare::date BETWEEN %s AND %s
        ORDER BY pl.data_creare DESC
    """, (start, end))
    loturi_introduse = cur.fetchall()

    cur.execute("""
        SELECT
            COALESCE(SUM(plante_bune), 0) as total_bune,
            COALESCE(SUM(plante_pierderi), 0) as total_pierderi,
            COALESCE(SUM(greutate_totala_kg), 0) as total_kg
        FROM harvest_records
        WHERE data_recoltare::date BETWEEN %s AND %s
    """, (start, end))
    totale = cur.fetchone()

    cur.close()
    db.close()

    return {
        "recolte": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "plante_bune": r[3], "plante_pierderi": r[4],
            "greutate_kg": float(r[5]) if r[5] else None,
            "calitate": r[6], "data_recoltare": r[7]
        } for r in recolte],
        "loturi_introduse": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "total_tavi": r[3], "data_creare": r[4]
        } for r in loturi_introduse],
        "totale": {
            "plante_bune": totale[0],
            "plante_pierderi": totale[1],
            "greutate_kg": float(totale[2]) if totale[2] else None
        }
    }

@app.get("/api/rapoarte/luna")
def raport_luna(luna: int, an: int):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT hr.id, pl.lot_code, s.nume as specie,
               hr.plante_bune, hr.plante_pierderi,
               hr.greutate_totala_kg, hr.calitate_generala, hr.data_recoltare
        FROM harvest_records hr
        JOIN production_lots pl ON pl.id = hr.lot_id
        JOIN species s ON s.id = pl.species_id
        WHERE EXTRACT(MONTH FROM hr.data_recoltare) = %s
        AND EXTRACT(YEAR FROM hr.data_recoltare) = %s
        ORDER BY hr.data_recoltare DESC
    """, (luna, an))
    recolte = cur.fetchall()

    cur.execute("""
        SELECT pl.id, pl.lot_code, s.nume, pl.total_tavi, pl.data_creare
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        WHERE EXTRACT(MONTH FROM pl.data_creare) = %s
        AND EXTRACT(YEAR FROM pl.data_creare) = %s
        ORDER BY pl.data_creare DESC
    """, (luna, an))
    loturi_introduse = cur.fetchall()

    cur.execute("""
        SELECT pl.id, pl.lot_code, s.nume, pl.data_recoltare
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        WHERE EXTRACT(MONTH FROM pl.data_recoltare) = %s
        AND EXTRACT(YEAR FROM pl.data_recoltare) = %s
        AND pl.status = 'recoltat'
        ORDER BY pl.data_recoltare DESC
    """, (luna, an))
    loturi_finalizate = cur.fetchall()

    cur.execute("""
        SELECT
            COALESCE(SUM(plante_bune), 0),
            COALESCE(SUM(plante_pierderi), 0),
            COALESCE(SUM(greutate_totala_kg), 0),
            CASE WHEN SUM(plante_bune + plante_pierderi) > 0
                THEN ROUND(SUM(plante_pierderi)::NUMERIC / SUM(plante_bune + plante_pierderi) * 100, 1)
                ELSE 0 END as rata_pierderi
        FROM harvest_records
        WHERE EXTRACT(MONTH FROM data_recoltare) = %s
        AND EXTRACT(YEAR FROM data_recoltare) = %s
    """, (luna, an))
    totale = cur.fetchone()

    cur.close()
    db.close()

    return {
        "recolte": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "plante_bune": r[3], "plante_pierderi": r[4],
            "greutate_kg": float(r[5]) if r[5] else None,
            "calitate": r[6], "data_recoltare": r[7]
        } for r in recolte],
        "loturi_introduse": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "total_tavi": r[3], "data_creare": r[4]
        } for r in loturi_introduse],
        "loturi_finalizate": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "data_recoltare": r[3]
        } for r in loturi_finalizate],
        "totale": {
            "plante_bune": totale[0],
            "plante_pierderi": totale[1],
            "greutate_kg": float(totale[2]) if totale[2] else None,
            "rata_pierderi": float(totale[3]) if totale[3] else 0
        }
    }

@app.get("/api/rapoarte/loturi-active")
def raport_loturi_active():
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT
            pl.id, pl.lot_code, s.nume as specie,
            gp.nume as faza, pl.total_tavi, pl.note,
            EXTRACT(DAY FROM NOW() - pl.data_faza_start)::INTEGER as zile_in_faza,
            gp.durata_zile, pl.data_faza_end_estimat,
            COUNT(lp.id) as pozitii_mapate
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        LEFT JOIN lot_positions lp ON lp.lot_id = pl.id AND lp.activ = true
        WHERE pl.status = 'activ'
        GROUP BY pl.id, pl.lot_code, s.nume, gp.nume,
                 pl.total_tavi, pl.note, pl.data_faza_start,
                 gp.durata_zile, pl.data_faza_end_estimat
        ORDER BY pl.data_creare DESC
    """)
    loturi = cur.fetchall()

    cur.close()
    db.close()

    return {
        "loturi": [{
            "id": r[0], "lot_code": r[1], "specie": r[2],
            "faza": r[3], "total_tavi": r[4], "note": r[5],
            "zile_in_faza": r[6] or 0, "durata_zile": r[7] or 0,
            "data_end_estimat": r[8], "pozitii_mapate": r[9]
        } for r in loturi]
    }

# =============================================
# SPECII SI FAZE CRESTERE
# =============================================

@app.get("/api/specii")
def get_specii():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT s.id, s.nume, s.categorie, s.descriere, s.activ,
               COUNT(gp.id) as nr_faze
        FROM species s
        LEFT JOIN growth_phases gp ON gp.species_id = s.id
        GROUP BY s.id ORDER BY s.nume
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "nume": r[1], "categorie": r[2],
             "descriere": r[3], "activ": r[4], "nr_faze": r[5]} for r in rows]

@app.post("/api/specii")
def add_specie(body: dict):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        INSERT INTO species (installation_id, nume, categorie, descriere, note, created_by)
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
    """, (1, body["nume"], body.get("categorie"), body.get("descriere"),
          body.get("note"), body.get("operator", "operator")))
    species_id = cur.fetchone()[0]

    for i, faza in enumerate(body.get("faze", []), 1):
        cur.execute("""
            INSERT INTO growth_phases
            (species_id, ordine, nume, durata_zile, descriere, plante_per_tava,
             notificare_cu_zile_inainte, temp_min, temp_max, umid_min, umid_max,
             ec_min, ec_max, ph_min, ph_max)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (species_id, i, faza["nume"], faza["durata_zile"],
              faza.get("descriere"), faza.get("plante_per_tava"),
              faza.get("notificare_cu_zile_inainte", 1),
              faza.get("temp_min"), faza.get("temp_max"),
              faza.get("umid_min"), faza.get("umid_max"),
              faza.get("ec_min"), faza.get("ec_max"),
              faza.get("ph_min"), faza.get("ph_max")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "id": species_id}

@app.get("/api/specii/{species_id}/faze")
def get_faze(species_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, ordine, nume, durata_zile, descriere, plante_per_tava,
               notificare_cu_zile_inainte, temp_min, temp_max, umid_min, umid_max,
               ec_min, ec_max, ph_min, ph_max
        FROM growth_phases WHERE species_id = %s ORDER BY ordine
    """, (species_id,))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "ordine": r[1], "nume": r[2], "durata_zile": r[3],
             "descriere": r[4], "plante_per_tava": r[5],
             "notificare_cu_zile_inainte": r[6],
             "temp_min": r[7], "temp_max": r[8],
             "umid_min": r[9], "umid_max": r[10],
             "ec_min": r[11], "ec_max": r[12],
             "ph_min": r[13], "ph_max": r[14]} for r in rows]

# =============================================
# LOTURI DE PRODUCTIE
# =============================================

@app.get("/api/loturi")
def get_loturi():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT pl.id, pl.lot_code, s.nume as specie, gp.nume as faza_curenta,
               pl.status, pl.data_creare, pl.data_faza_start,
               pl.data_faza_end_estimat, pl.total_tavi, pl.plante_per_tava,
               pl.tavi_nemapate, pl.note,
               EXTRACT(DAY FROM NOW() - pl.data_faza_start)::INTEGER as zile_in_faza,
               gp.durata_zile, pl.parent_lot_id
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        WHERE pl.status != 'recoltat'
        ORDER BY pl.data_creare DESC
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "lot_code": r[1], "specie": r[2], "faza_curenta": r[3],
             "status": r[4], "data_creare": r[5], "data_faza_start": r[6],
             "data_faza_end_estimat": r[7], "total_tavi": r[8],
             "plante_per_tava": r[9], "tavi_nemapate": r[10], "note": r[11],
             "zile_in_faza": r[12], "durata_zile": r[13],
             "parent_lot_id": r[14]} for r in rows]

@app.post("/api/loturi")
def create_lot(body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT generate_lot_code()")
    lot_code = cur.fetchone()[0]

    cur.execute("""
        SELECT id, durata_zile FROM growth_phases
        WHERE species_id = %s ORDER BY ordine LIMIT 1
    """, (body["species_id"],))
    prima_faza = cur.fetchone()

    data_end = datetime.now() + timedelta(days=prima_faza[1]) if prima_faza and prima_faza[1] > 0 else None

    cur.execute("""
        INSERT INTO production_lots
        (lot_code, installation_id, species_id, faza_curenta_id, total_tavi,
         plante_per_tava, tavi_nemapate, note, created_by, data_faza_end_estimat)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (lot_code, 1, body["species_id"], prima_faza[0] if prima_faza else None,
          body["total_tavi"], body["plante_per_tava"], body["total_tavi"],
          body.get("note"), body.get("operator", "operator"), data_end))
    lot_id = cur.fetchone()[0]

    cur.execute("""
        INSERT INTO lot_history (lot_id, tip_eveniment, descriere, faza_noua, operator)
        VALUES (%s, %s, %s, %s, %s)
    """, (lot_id, "creare",
          f"Lot creat cu {body['total_tavi']} tavi x {body['plante_per_tava']} plante",
          prima_faza[0] if prima_faza else None, body.get("operator", "operator")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "id": lot_id, "lot_code": lot_code}

@app.put("/api/loturi/{lot_id}/schimba-faza")
def schimba_faza(lot_id: int, body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT faza_curenta_id, species_id FROM production_lots WHERE id = %s", (lot_id,))
    lot = cur.fetchone()
    if not lot:
        return {"status": "error", "mesaj": "Lotul nu a fost găsit"}

    cur.execute("""
        SELECT id, nume, durata_zile FROM growth_phases
        WHERE species_id = %s AND ordine > (
            SELECT ordine FROM growth_phases WHERE id = %s
        ) ORDER BY ordine LIMIT 1
    """, (lot[1], lot[0]))
    urm_faza = cur.fetchone()

    if not urm_faza:
        return {"status": "error", "mesaj": "Nu mai există faze următoare"}

    data_end = datetime.now() + timedelta(days=urm_faza[2]) if urm_faza[2] > 0 else None

    cur.execute("SELECT nume FROM growth_phases WHERE id = %s", (lot[0],))
    faza_veche = cur.fetchone()

    cur.execute("""
        UPDATE production_lots
        SET faza_curenta_id = %s, data_faza_start = NOW(),
            data_faza_end_estimat = %s, updated_at = NOW()
        WHERE id = %s
    """, (urm_faza[0], data_end, lot_id))

    cur.execute("""
        INSERT INTO lot_history (lot_id, tip_eveniment, descriere, faza_veche, faza_noua, operator, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (lot_id, "schimbare_faza", f"Trecut la faza: {urm_faza[1]}",
          faza_veche[0] if faza_veche else None,
          urm_faza[1], body.get("operator", "operator"), body.get("note")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "faza_noua": urm_faza[1]}

@app.put("/api/loturi/{lot_id}/revino-faza")
def revino_faza(lot_id: int, body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT faza_curenta_id, species_id FROM production_lots WHERE id = %s", (lot_id,))
    lot = cur.fetchone()
    if not lot:
        return {"status": "error", "mesaj": "Lotul nu a fost găsit"}

    cur.execute("""
        SELECT id, nume, durata_zile FROM growth_phases
        WHERE species_id = %s AND ordine < (
            SELECT ordine FROM growth_phases WHERE id = %s
        ) ORDER BY ordine DESC LIMIT 1
    """, (lot[1], lot[0]))
    faza_prec = cur.fetchone()

    if not faza_prec:
        return {"status": "error", "mesaj": "Aceasta este prima fază, nu se poate reveni"}

    data_end = datetime.now() + timedelta(days=faza_prec[2]) if faza_prec[2] > 0 else None

    cur.execute("SELECT nume FROM growth_phases WHERE id = %s", (lot[0],))
    faza_curenta_nume = cur.fetchone()

    cur.execute("""
        UPDATE production_lots
        SET faza_curenta_id = %s, data_faza_start = NOW(),
            data_faza_end_estimat = %s, updated_at = NOW()
        WHERE id = %s
    """, (faza_prec[0], data_end, lot_id))

    cur.execute("""
        INSERT INTO lot_history
        (lot_id, tip_eveniment, descriere, faza_veche, faza_noua, operator, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (lot_id, "revenire_faza", f"Revenire la faza: {faza_prec[1]}",
          faza_curenta_nume[0] if faza_curenta_nume else None,
          faza_prec[1], body.get("operator", "operator"), "Revenire manuală"))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "faza_noua": faza_prec[1]}

# =============================================
# MAPARE POZITII HALA
# =============================================

@app.get("/api/hala/status")
def get_hala_status():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM hala_status")
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"modul": r[0], "nivel": r[1], "pozitie_cod": r[2],
             "shelf_id": r[3], "capacitate_tavi": r[4],
             "tavi_ocupate": r[5], "tavi_libere": r[6],
             "nr_loturi_active": r[7]} for r in rows]

@app.get("/api/hala/pozitie/{shelf_id}")
def get_pozitie_detalii(shelf_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT lp.id, lp.lot_id, pl.lot_code, s.nume as specie,
               gp.nume as faza, lp.tavi_count, lp.plante_per_tava,
               lp.data_intrare,
               EXTRACT(DAY FROM NOW() - pl.data_faza_start)::INTEGER as zile_in_faza,
               gp.durata_zile, pl.data_faza_end_estimat,
               pl.species_id, pl.faza_curenta_id
        FROM lot_positions lp
        JOIN production_lots pl ON pl.id = lp.lot_id
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        WHERE lp.shelf_id = %s AND lp.activ = true
    """, (shelf_id,))
    rows = cur.fetchall()

    cur.execute("SELECT capacitate_tavi, plante_per_tava_max FROM shelf_config WHERE shelf_id = %s", (shelf_id,))
    config_row = cur.fetchone()
    capacitate = config_row[0] if config_row else 110
    plante_max = config_row[1] if config_row else 20

    cur.close()
    db.close()
    return {
        "shelf_id": shelf_id,
        "capacitate_tavi": capacitate,
        "plante_per_tava_max": plante_max,
        "loturi": [{"position_id": r[0], "lot_id": r[1], "lot_code": r[2],
                    "specie": r[3], "faza": r[4], "tavi_count": r[5],
                    "plante_per_tava": r[6], "data_intrare": r[7],
                    "zile_in_faza": r[8], "durata_zile": r[9],
                    "data_end_estimat": r[10], "species_id": r[11],
                    "faza_curenta_id": r[12]} for r in rows]
    }

@app.post("/api/hala/adauga-lot")
def adauga_lot_pozitie(body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT capacitate_tavi, plante_per_tava_max,
               capacitate_tavi - COALESCE(
                   (SELECT SUM(tavi_count) FROM lot_positions
                    WHERE shelf_id = %s AND activ = true), 0
               ) as tavi_libere
        FROM shelf_config WHERE shelf_id = %s
    """, (body["shelf_id"], body["shelf_id"]))
    config = cur.fetchone()

    if not config:
        return {"status": "error", "mesaj": "Configurație poziție negăsită"}

    capacitate_tavi, plante_max, tavi_libere = config

    if body["tavi_count"] > 110:
        return {"status": "error", "mesaj": "Maxim 110 tavi alveolare per poziție"}

    if body["tavi_count"] > tavi_libere:
        return {"status": "error", "mesaj": f"Depășit! Doar {int(tavi_libere)} tavi disponibile din {int(capacitate_tavi)} total"}

    if body.get("plante_per_tava", 0) > plante_max:
        return {"status": "error", "mesaj": f"Maxim {plante_max} plante per tavă alveolară"}

    cur.execute("""
        INSERT INTO lot_positions (lot_id, shelf_id, tavi_count, plante_per_tava, created_by)
        VALUES (%s, %s, %s, %s, %s) RETURNING id
    """, (body["lot_id"], body["shelf_id"], body["tavi_count"],
          body["plante_per_tava"], body.get("operator", "operator")))
    pos_id = cur.fetchone()[0]

    cur.execute("""
        UPDATE production_lots
        SET tavi_nemapate = GREATEST(0, tavi_nemapate - %s), updated_at = NOW()
        WHERE id = %s
    """, (body["tavi_count"], body["lot_id"]))

    cur.execute("""
        INSERT INTO lot_history (lot_id, tip_eveniment, descriere, pozitie_destinatie, tavi_afectate, operator)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (body["lot_id"], "mapare",
          f"Mapat {body['tavi_count']} tavi x {body['plante_per_tava']} plante",
          str(body["shelf_id"]), body["tavi_count"], body.get("operator", "operator")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "id": pos_id}

@app.post("/api/hala/transfer")
def transfer_lot(body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT capacitate_tavi - COALESCE(
            (SELECT SUM(tavi_count) FROM lot_positions
             WHERE shelf_id = %s AND activ = true), 0
        ) as tavi_libere
        FROM shelf_config WHERE shelf_id = %s
    """, (body["shelf_id_dest"], body["shelf_id_dest"]))
    result = cur.fetchone()

    if not result or body["tavi_count"] > result[0]:
        tavi_libere = result[0] if result else 0
        return {"status": "error", "mesaj": f"Doar {int(tavi_libere)} tavi disponibile la destinație"}

    cur.execute("""
        UPDATE lot_positions SET tavi_count = tavi_count - %s WHERE id = %s
    """, (body["tavi_count"], body["position_id"]))

    cur.execute("SELECT tavi_count, lot_id FROM lot_positions WHERE id = %s", (body["position_id"],))
    row = cur.fetchone()
    tavi_ramase, lot_id = row

    if tavi_ramase <= 0:
        cur.execute("""
            UPDATE lot_positions SET activ = false, data_iesire = NOW(), motiv_iesire = 'transfer'
            WHERE id = %s
        """, (body["position_id"],))

    cur.execute("""
        INSERT INTO lot_positions (lot_id, shelf_id, tavi_count, plante_per_tava, created_by)
        SELECT lot_id, %s, %s, plante_per_tava, %s FROM lot_positions WHERE id = %s
        RETURNING id
    """, (body["shelf_id_dest"], body["tavi_count"],
          body.get("operator", "operator"), body["position_id"]))

    cur.execute("""
        INSERT INTO lot_history
        (lot_id, tip_eveniment, descriere, pozitie_sursa, pozitie_destinatie, tavi_afectate, operator, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """, (lot_id, "transfer", f"Transfer {body['tavi_count']} tavi",
          str(body["position_id"]), str(body["shelf_id_dest"]),
          body["tavi_count"], body.get("operator", "operator"), body.get("note")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok"}

@app.get("/api/hala/pozitii-libere")
def get_pozitii_libere(tavi_necesare: int = 1):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT modul, nivel, pozitie_cod, shelf_id, capacitate_tavi, tavi_libere
        FROM hala_status WHERE tavi_libere >= %s ORDER BY modul, nivel
    """, (tavi_necesare,))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"modul": r[0], "nivel": r[1], "pozitie_cod": r[2],
             "shelf_id": r[3], "capacitate_tavi": r[4], "tavi_libere": r[5]} for r in rows]

# =============================================
# RECOLTARE
# =============================================

@app.post("/api/loturi/{lot_id}/recoltare")
def recoltare(lot_id: int, body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT DISTINCT ON (s.id) s.nume, sr.valoare, s.unitate
        FROM sensors s JOIN sensor_readings sr ON sr.sensor_id = s.id
        ORDER BY s.id, sr.time DESC
    """)
    senzori = cur.fetchall()
    snapshot = {r[0]: {"valoare": r[1], "unitate": r[2]} for r in senzori}

    plante_bune = body.get("plante_bune", 0)
    plante_pierderi = body.get("plante_pierderi", 0)
    tip_recoltare = body.get("tip_recoltare", "total")

    cur.execute("""
        INSERT INTO harvest_records
        (lot_id, installation_id, operator, tavi_recoltate, plante_bune,
         plante_pierderi, greutate_totala_kg, calitate_generala, note, sensor_snapshot)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (lot_id, 1, body.get("operator", "operator"),
          body.get("tavi_recoltate"), plante_bune, plante_pierderi,
          body.get("greutate_totala_kg"),
          body.get("calitate_generala", "buna"),
          body.get("note"),
          psycopg2.extras.Json(snapshot) if snapshot else None))
    harvest_id = cur.fetchone()[0]

    if tip_recoltare == "total":
        cur.execute("""
            UPDATE lot_positions SET activ = false, data_iesire = NOW(), motiv_iesire = 'recoltat'
            WHERE lot_id = %s AND activ = true
        """, (lot_id,))
        cur.execute("""
            UPDATE production_lots SET status = 'recoltat', data_recoltare = NOW(), updated_at = NOW()
            WHERE id = %s
        """, (lot_id,))
        descriere = f"Recoltare totala: {plante_bune} bune, {plante_pierderi} pierderi"
    else:
        tavi_recoltate = body.get("tavi_recoltate", 0)
        position_id = body.get("position_id")
        if position_id and tavi_recoltate > 0:
            cur.execute("""
                UPDATE lot_positions SET tavi_count = tavi_count - %s WHERE id = %s
            """, (tavi_recoltate, position_id))
            cur.execute("SELECT tavi_count FROM lot_positions WHERE id = %s", (position_id,))
            tavi_ramase = cur.fetchone()[0]
            if tavi_ramase <= 0:
                cur.execute("""
                    UPDATE lot_positions SET activ = false, data_iesire = NOW(), motiv_iesire = 'recoltat_partial'
                    WHERE id = %s
                """, (position_id,))
        descriere = f"Recoltare partiala: {tavi_recoltate} tavi, {plante_bune} bune, {plante_pierderi} pierderi"

    cur.execute("""
        INSERT INTO lot_history (lot_id, tip_eveniment, descriere, operator, note)
        VALUES (%s, %s, %s, %s, %s)
    """, (lot_id, "recoltare", descriere,
          body.get("operator", "operator"), body.get("note")))

    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "harvest_id": harvest_id}

@app.get("/api/loturi/{lot_id}/istoric")
def get_lot_istoric(lot_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, timestamp, tip_eveniment, descriere, faza_veche,
               faza_noua, pozitie_sursa, pozitie_destinatie,
               tavi_afectate, operator, note
        FROM lot_history WHERE lot_id = %s ORDER BY timestamp DESC
    """, (lot_id,))
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "timestamp": r[1], "tip_eveniment": r[2],
             "descriere": r[3], "faza_veche": r[4], "faza_noua": r[5],
             "pozitie_sursa": r[6], "pozitie_destinatie": r[7],
             "tavi_afectate": r[8], "operator": r[9], "note": r[10]} for r in rows]

# =============================================
# UPLOAD IMAGINI
# =============================================

@app.post("/api/imagini/upload")
async def upload_imagine(
    file: UploadFile = File(...),
    lot_id: int = Form(None),
    shelf_id: int = Form(None),
    operator: str = Form("operator"),
    context_note: str = Form(None)
):
    try:
        ext = file.filename.split(".")[-1].lower()
        if ext not in ["jpg", "jpeg", "png", "webp"]:
            return {"status": "error", "mesaj": "Format nesuportat. Foloseste JPG, PNG sau WEBP."}

        filename = f"{uuid.uuid4()}.{ext}"
        filepath = f"images/{filename}"

        with open(filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        filesize_kb = os.path.getsize(filepath) // 1024
        db = get_db()
        cur = db.cursor()

        cur.execute("""
            SELECT DISTINCT ON (s.id) s.nume, sr.valoare, s.unitate
            FROM sensors s JOIN sensor_readings sr ON sr.sensor_id = s.id
            ORDER BY s.id, sr.time DESC
        """)
        senzori = cur.fetchall()
        snapshot = {r[0]: {"valoare": r[1], "unitate": r[2]} for r in senzori}

        cur.execute("""
            INSERT INTO plant_images
            (installation_id, lot_id, shelf_id, filepath, filename,
             filesize_kb, operator, context_note, sensor_snapshot)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """, (1, lot_id, shelf_id, filepath, filename, filesize_kb,
              operator, context_note,
              psycopg2.extras.Json(snapshot) if snapshot else None))
        image_id = cur.fetchone()[0]
        db.commit()
        cur.close()
        db.close()
        return {"status": "ok", "id": image_id, "filename": filename,
                "filepath": filepath, "filesize_kb": filesize_kb}
    except Exception as e:
        return {"status": "error", "mesaj": str(e)}

@app.post("/api/imagini/{image_id}/analizeaza")
def analizeaza_imagine(image_id: int, body: dict = {}):
    try:
        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
        db = get_db()
        cur = db.cursor()

        cur.execute("SELECT filepath, sensor_snapshot, lot_id FROM plant_images WHERE id = %s", (image_id,))
        img = cur.fetchone()
        if not img:
            return {"status": "error", "mesaj": "Imaginea nu a fost gasita"}

        with open(img[0], "rb") as f:
            import base64
            img_data = base64.standard_b64encode(f.read()).decode("utf-8")

        ext = img[0].split(".")[-1].lower()
        media_type = "image/jpeg" if ext in ["jpg", "jpeg"] else f"image/{ext}"

        context_senzori = ""
        if img[1]:
            context_senzori = ", ".join([f"{k}: {v['valoare']} {v['unitate']}" for k, v in img[1].items()])

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1000,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": img_data}},
                    {"type": "text", "text": f"""Esti un expert in vertical farming si fitosanitar.
Analizeaza aceasta imagine de planta si identifica:
1. Simptome vizibile
2. Diagnostic probabil
3. Cauze posibile
4. Actiuni recomandate imediat
Date senzori: {context_senzori}
Raspunde in romana, structurat si concis."""}
                ]
            }]
        )

        analiza = message.content[0].text
        cur.execute("""
            UPDATE plant_images
            SET ai_analysis = %s, diagnostic = %s, actiune_recomandata = %s
            WHERE id = %s
        """, (psycopg2.extras.Json({"analiza_completa": analiza}),
              analiza[:200], analiza, image_id))
        db.commit()
        cur.close()
        db.close()
        return {"status": "ok", "analiza": analiza}
    except Exception as e:
        return {"status": "error", "mesaj": str(e)}

@app.get("/api/imagini")
def get_imagini(lot_id: int = None, shelf_id: int = None, limit: int = 20):
    db = get_db()
    cur = db.cursor()
    where = ["i.installation_id = 1"]
    params = []
    if lot_id:
        where.append("i.lot_id = %s")
        params.append(lot_id)
    if shelf_id:
        where.append("i.shelf_id = %s")
        params.append(shelf_id)
    params.append(limit)
    cur.execute(f"""
        SELECT i.id, i.timestamp, i.filename, i.filepath,
               i.operator, i.context_note, i.diagnostic,
               i.severitate, i.rezolvat, i.lot_id, i.shelf_id
        FROM plant_images i WHERE {' AND '.join(where)}
        ORDER BY i.timestamp DESC LIMIT %s
    """, params)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "timestamp": r[1], "filename": r[2], "filepath": r[3],
             "operator": r[4], "context_note": r[5], "diagnostic": r[6],
             "severitate": r[7], "rezolvat": r[8], "lot_id": r[9],
             "shelf_id": r[10]} for r in rows]

# =============================================
# RAPOARTE PRODUCTIE
# =============================================

@app.get("/api/rapoarte/productie")
def raport_productie():
    db = get_db()
    cur = db.cursor()

    cur.execute("SELECT COUNT(*) as total, SUM(tavi_libere) as libere, SUM(tavi_ocupate) as ocupate FROM hala_status")
    hala = cur.fetchone()

    cur.execute("""
        SELECT pl.lot_code, s.nume, gp.nume as faza,
               pl.total_tavi, pl.tavi_nemapate, pl.data_faza_end_estimat,
               EXTRACT(DAY FROM pl.data_faza_end_estimat - NOW())::INTEGER as zile_pana_schimbare
        FROM production_lots pl
        JOIN species s ON s.id = pl.species_id
        LEFT JOIN growth_phases gp ON gp.id = pl.faza_curenta_id
        WHERE pl.status = 'activ' ORDER BY pl.data_faza_end_estimat ASC
    """)
    loturi_active = cur.fetchall()

    cur.execute("""
        SELECT s.nume, COUNT(hr.id) as nr_recolte,
               SUM(hr.plante_bune) as bune, SUM(hr.plante_pierderi) as pierderi,
               ROUND(AVG(hr.plante_pierderi::FLOAT / NULLIF(hr.plante_bune + hr.plante_pierderi, 0) * 100)::NUMERIC, 1) as pct_pierderi
        FROM harvest_records hr
        JOIN production_lots pl ON pl.id = hr.lot_id
        JOIN species s ON s.id = pl.species_id
        GROUP BY s.nume ORDER BY nr_recolte DESC
    """)
    statistici_recoltare = cur.fetchall()

    cur.close()
    db.close()

    return {
        "hala": {
            "total_pozitii": hala[0],
            "tavi_libere": int(hala[1]) if hala[1] else 0,
            "tavi_ocupate": int(hala[2]) if hala[2] else 0,
        },
        "loturi_active": [{"lot_code": r[0], "specie": r[1], "faza": r[2],
                           "total_tavi": r[3], "tavi_nemapate": r[4],
                           "data_end_estimat": r[5], "zile_pana_schimbare": r[6]} for r in loturi_active],
        "statistici_recoltare": [{"specie": r[0], "nr_recolte": r[1],
                                   "plante_bune": r[2], "plante_pierderi": r[3],
                                   "pct_pierderi": float(r[4]) if r[4] else 0} for r in statistici_recoltare]
    }

# =============================================
# CAZURI REZOLVATE (RAG)
# =============================================

@app.get("/api/resolved-cases")
def get_resolved_cases():
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT id, time, problema, cauza_identificata, solutia_aplicata,
               rezultat, timp_rezolvare_minute, operator
        FROM resolved_cases ORDER BY time DESC LIMIT 50
    """)
    rows = cur.fetchall()
    cur.close()
    db.close()
    return [{"id": r[0], "time": r[1], "problema": r[2],
             "cauza_identificata": r[3], "solutia_aplicata": r[4],
             "rezultat": r[5], "timp_rezolvare_minute": r[6],
             "operator": r[7]} for r in rows]

@app.post("/api/resolved-cases")
def add_resolved_case(body: dict):
    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT DISTINCT ON (s.id) s.nume, sr.valoare, s.unitate
        FROM sensors s JOIN sensor_readings sr ON sr.sensor_id = s.id
        ORDER BY s.id, sr.time DESC
    """)
    senzori = cur.fetchall()
    snapshot = {r[0]: {"valoare": r[1], "unitate": r[2]} for r in senzori}

    cur.execute("""
        INSERT INTO resolved_cases
        (installation_id, problema, cauza_identificata, solutia_aplicata,
         rezultat, timp_rezolvare_minute, operator, sensor_snapshot)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (1, body.get("problema"), body.get("cauza_identificata"),
          body.get("solutia_aplicata"), body.get("rezultat"),
          body.get("timp_rezolvare_minute"),
          body.get("operator", "operator"),
          psycopg2.extras.Json(snapshot) if snapshot else None))
    new_id = cur.fetchone()[0]
    db.commit()
    cur.close()
    db.close()
    return {"status": "ok", "id": new_id}

# =============================================
# PLC — CITIRE SI SCRIERE MODBUS
# =============================================

@app.post("/api/plc/scrie")
def plc_scrie(body: dict):
    cheie = body.get("cheie")
    valoare = body.get("valoare")

    if cheie not in plc_config.REGISTRE:
        return {"status": "error", "mesaj": f"Cheia {cheie} nu exista in config"}

    index = plc_config.REGISTRE[cheie]["index"]
    ok = scrie_modbus(index, valoare)
    return {"status": "ok" if ok else "error"}

@app.get("/api/plc/citeste")
def plc_citeste():
    try:
        client = ModbusClient(host=plc_config.MODBUS_HOST, port=plc_config.MODBUS_PORT)
        client.connect()
        result = client.read_holding_registers(
            address=0,
            count=82,
            device_id=plc_config.MODBUS_DEVICE_ID
        )
        client.close()

        if not hasattr(result, 'registers'):
            return {"status": "error", "mesaj": "Raspuns invalid PLC"}

        valori = {}
        for nume, info in plc_config.REGISTRE.items():
            idx = info["index"]
            if idx >= len(result.registers):
                continue
            val_bruta = result.registers[idx]
            tip = info["tip"]
            sensor_tip = info.get("sensor_tip", "")

            if tip == "bool":
                valori[nume] = bool(val_bruta)
            elif sensor_tip in ["temperatura", "umiditate"]:
                valori[nume] = round(val_bruta / 10.0, 1)
            elif tip == "real":
                valori[nume] = float(val_bruta)
            else:
                valori[nume] = int(val_bruta)

        return {"status": "ok", "valori": valori}
    except Exception as e:
        return {"status": "error", "mesaj": str(e)}