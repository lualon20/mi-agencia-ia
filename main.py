import os
from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import create_all, Column, Integer, String, Float, DateTime, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime, timedelta
import openai
import stripe
from apscheduler.schedulers.background import BackgroundScheduler
import smtplib
from email.mime.text import MIMEText
from dotenv import load_dotenv

# 1. CONFIGURACIÓN INICIAL
load_dotenv()
app = FastAPI()

# Configuración de APIs (Se llenan en la nube como Variables de Entorno)
openai.api_key = os.getenv("OPENAI_API_KEY")
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
CORREO_AGENCIA = os.getenv("CORREO_AGENCIA")
PASSWORD_CORREO = os.getenv("PASSWORD_CORREO")

# 2. BASE DE DATOS
engine = create_engine("sqlite:///./agencia_ia.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class UsuarioDB(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True)
    plan = Column(String) # mensual, anual
    fecha_expiracion = Column(DateTime)

class TransaccionDB(Base):
    __tablename__ = "contabilidad"
    id = Column(Integer, primary_key=True, index=True)
    concepto = Column(String)
    monto = Column(Float)
    tipo = Column(String) # ingreso, egreso
    fecha = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 3. PROGRAMADOR DE CORREOS (SCHEDULER)
scheduler = BackgroundScheduler()
scheduler.start()

def enviar_notificacion(asunto, mensaje_cuerpo, destino=None):
    if not destino: destino = CORREO_AGENCIA
    try:
        msg = MIMEText(mensaje_cuerpo)
        msg['Subject'] = asunto
        msg['From'] = CORREO_AGENCIA
        msg['To'] = destino
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(CORREO_AGENCIA, PASSWORD_CORREO)
            server.send_message(msg)
    except Exception as e:
        print(f"Error envío correo: {e}")

# 4. ENDPOINTS (FUNCIONES)
@app.get("/panel", response_class=HTMLResponse)
async def ver_panel():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.post("/crear-sesion-pago")
async def crear_sesion_pago(nombre_cliente: str, tipo_plan: str):
    precios = {"mensual": "price_ID_MENSUAL", "anual": "price_ID_ANUAL"}
    session = stripe.checkout.Session.create(
        payment_method_types=['card'],
        line_items=[{'price': precios.get(tipo_plan), 'quantity': 1}],
        mode='subscription',
        success_url='http://127.0.0.1:8000/panel',
        cancel_url='http://127.0.0.1:8000/panel',
        client_reference_id=nombre_cliente
    )
    return {"url": session.url}

@app.post("/programar-correo")
async def programar_correo(email_destino: str, asunto: str, mensaje: str, fecha_envio: str):
    fecha_dt = datetime.strptime(fecha_envio, "%Y-%m-%d %H:%M:%S")
    scheduler.add_job(enviar_notificacion, 'date', run_date=fecha_dt, args=[asunto, mensaje, email_destino])
    return {"estado": "Programado", "fecha": fecha_dt}

@app.post("/analizar-documento")
async def analizar_documento(cliente: str = Form(...), instruccion: str = Form(...), archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    # Simulación de respuesta IA y cobro
    analisis = f"IA dice: He procesado tu archivo siguiendo la orden: {instruccion}"
    nueva_transaccion = TransaccionDB(concepto=f"Análisis IA - {cliente}", monto=5.0, tipo="ingreso")
    db.add(nueva_transaccion)
    db.commit()
    return {"analisis": analisis}
