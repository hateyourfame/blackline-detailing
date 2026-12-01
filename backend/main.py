import os, sqlite3, secrets, logging, time, threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from fastapi import FastAPI, HTTPException, Response, Request as IncomingRequest, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv

load_dotenv()
DB = os.getenv('DATABASE_PATH', 'blackline.db')
PASSWORD = os.getenv('ADMIN_PASSWORD', '')
TOKEN = os.getenv('SESSION_SECRET', '')
app = FastAPI(title='BLACKLINE API')
# Sessions are local to this process and expire after eight hours.
sessions = {}
sessions_lock = threading.Lock()
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','), allow_credentials=True, allow_methods=['GET','POST','PATCH'], allow_headers=['Content-Type'])
@contextmanager
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally: con.close()
def init_db():
    with db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS leads (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL, car TEXT NOT NULL, service TEXT NOT NULL, car_class TEXT NOT NULL, options TEXT NOT NULL, price INTEGER NOT NULL, status TEXT NOT NULL DEFAULT "Новая", created_at TEXT NOT NULL)')
init_db()
class Lead(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=7, max_length=30)
    car: str = Field(min_length=2, max_length=100)
    service: Literal['Полировка','Химчистка','Керамическое покрытие','Защитная плёнка','Детейлинг-мойка']
    car_class: Literal['Компакт','Седан','Кроссовер','Внедорожник']
    options: list[Literal['Уход за кожей','Очистка дисков','Антидождь']] = []
    @field_validator('name','phone','car')
    @classmethod
    def clean(cls, v):
        v = v.strip()
        if len(v) < 2: raise ValueError('Заполните поле')
        return v
    @field_validator('phone')
    @classmethod
    def phone_valid(cls, v):
        if sum(ch.isdigit() for ch in v) < 10: raise ValueError('Укажите телефон полностью')
        return v
class Login(BaseModel):
    password: str
class Status(BaseModel):
    status: Literal['Новая','В работе','Завершена']
SERVICES = {'Полировка':18000,'Химчистка':12000,'Керамическое покрытие':25000,'Защитная плёнка':80000,'Детейлинг-мойка':4000}
OPTIONS = {'Уход за кожей':3500,'Очистка дисков':2500,'Антидождь':2000}
MULTIPLIERS = {'Компакт':1,'Седан':1.15,'Кроссовер':1.3,'Внедорожник':1.5}
def check_admin(request: IncomingRequest):
    session = request.cookies.get('admin_session', '')
    with sessions_lock:
        expiry = sessions.get(session, 0)
        if expiry <= time.time():
            sessions.pop(session, None)
            raise HTTPException(401, 'Требуется вход')
def notify(lead, price):
    bot, chat = os.getenv('TELEGRAM_BOT_TOKEN'), os.getenv('TELEGRAM_CHAT_ID')
    if not bot or not chat: return
    message = f'Новая заявка BLACKLINE\nИмя: {lead.name}\nТелефон: {lead.phone}\nАвтомобиль: {lead.car}\nКласс: {lead.car_class}\nУслуга: {lead.service}\nОпции: {", ".join(lead.options) or "нет"}\nОриентировочно: {price} ₽'
    try:
        req = Request(f'https://api.telegram.org/bot{bot}/sendMessage', data=urlencode({'chat_id':chat,'text':message}).encode())
        with urlopen(req, timeout=5) as response: response.read()
    except Exception: logging.warning('Telegram notification failed')
@app.get('/api/health')
def health(): return {'ok': True}
@app.post('/api/leads', status_code=201)
def create_lead(lead: Lead):
    price = round(SERVICES[lead.service]*MULTIPLIERS[lead.car_class] + sum(OPTIONS[o] for o in set(lead.options)))
    with db() as c:
        cur = c.execute('INSERT INTO leads (name,phone,car,service,car_class,options,price,created_at) VALUES (?,?,?,?,?,?,?,?)', (lead.name,lead.phone,lead.car,lead.service,lead.car_class,', '.join(dict.fromkeys(lead.options)),price,datetime.now(timezone.utc).isoformat()))
        lead_id=cur.lastrowid
    notify(lead,price)
    return {'id':lead_id, 'price':price}
@app.post('/api/admin/login')
def login(data: Login, response: Response):
    if not PASSWORD or not TOKEN: raise HTTPException(503, 'Админ-панель не настроена')
    if not secrets.compare_digest(data.password.encode(), PASSWORD.encode()): raise HTTPException(401, 'Неверный пароль')
    session = secrets.token_urlsafe(32)
    with sessions_lock:
        now = time.time()
        for key in [key for key, expiry in sessions.items() if expiry <= now]: sessions.pop(key, None)
        sessions[session] = now + 28800
    response.set_cookie('admin_session',session,httponly=True,samesite='strict',secure=os.getenv('COOKIE_SECURE','false').lower()=='true',max_age=28800)
    return {'ok':True}
@app.post('/api/admin/logout')
def logout(request: IncomingRequest, response: Response):
    with sessions_lock:
        sessions.pop(request.cookies.get('admin_session', ''), None)
    response.delete_cookie('admin_session'); return {'ok':True}
@app.get('/api/admin/leads',dependencies=[Depends(check_admin)])
def leads():
    with db() as c: return [dict(row) for row in c.execute('SELECT * FROM leads ORDER BY id DESC')]
@app.patch('/api/admin/leads/{lead_id}',dependencies=[Depends(check_admin)])
def update(lead_id: int, data: Status):
    with db() as c:
        cur = c.execute('UPDATE leads SET status=? WHERE id=?',(data.status,lead_id))
        if not cur.rowcount: raise HTTPException(404,'Заявка не найдена')
    return {'ok':True}
