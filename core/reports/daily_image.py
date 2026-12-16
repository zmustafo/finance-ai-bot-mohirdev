"""
Генератор ежедневного отчёта — Clean v4.
Чистый дизайн, правильная вёрстка, только язык пользователя.
"""
import io, os, math
from datetime import datetime
from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from core.utils.tz import now_tashkent
from db.models.transaction import Transaction, TransactionType

W, H = 720, 1000

BG_TOP   = (8,  12, 30)
BG_BOT   = (14, 20, 46)
CARD     = (22, 28, 56)
CARD2    = (28, 35, 66)
GREEN    = (0,  210, 160)
GREEN_D  = (0,   55,  45)
RED      = (255,  75,  90)
RED_D    = ( 65,  18,  25)
BLUE     = ( 80, 170, 255)
BLUE_D   = ( 15,  50,  90)
GOLD     = (255, 185,  50)
GOLD_D   = ( 65,  48,  10)
WHITE    = (255, 255, 255)
GRAY1    = (210, 215, 235)
GRAY2    = (140, 148, 175)
GRAY3    = ( 55,  63,  95)
LINE     = ( 30,  38,  70)
ACCENT   = ( 91, 110, 254)

AUTO_SOURCES = {"debt_given", "debt_taken", "debt_returned", "debt_paid"}

_HERE = os.path.dirname(os.path.abspath(__file__))

def _font(size, bold=False):
    from PIL import ImageFont
    name = "NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf"
    path = os.path.join(_HERE, "fonts", name)
    if os.path.exists(path):
        try: return ImageFont.truetype(path, size)
        except: pass
    fallbacks = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in fallbacks:
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except: pass
    return ImageFont.load_default()

def _fmt(v: float) -> str:
    return f"{int(v):,}".replace(",", " ")

def _gradient(img):
    w, h = img.size
    px = img.load()
    for y in range(h):
        t = y / h
        r = int(BG_TOP[0]*(1-t) + BG_BOT[0]*t)
        g = int(BG_TOP[1]*(1-t) + BG_BOT[1]*t)
        b = int(BG_TOP[2]*(1-t) + BG_BOT[2]*t)
        for x in range(w):
            px[x, y] = (r, g, b)

def _glow(img, cx, cy, rad, color, strength=25):
    px = img.load()
    iw, ih = img.size
    for dy in range(-rad, rad+1, 3):
        for dx in range(-rad, rad+1, 3):
            d = math.sqrt(dx*dx + dy*dy)
            if d > rad: continue
            xi, yi = cx+dx, cy+dy
            if not (0<=xi<iw and 0<=yi<ih): continue
            t = (1 - d/rad)**2
            a = int(strength * t)
            c = px[xi, yi]
            px[xi, yi] = tuple(min(255, c[i]+int((color[i]-c[i])*a/255)) for i in range(3))

def _rr(draw, x0, y0, x1, y1, r, fill=None, outline=None, lw=1):
    """Скруглённый прямоугольник через pieslice."""
    if fill:
        draw.pieslice([x0,y0,x0+2*r,y0+2*r], 180, 270, fill=fill)
        draw.pieslice([x1-2*r,y0,x1,y0+2*r], 270, 360, fill=fill)
        draw.pieslice([x0,y1-2*r,x0+2*r,y1],  90, 180, fill=fill)
        draw.pieslice([x1-2*r,y1-2*r,x1,y1],   0,  90, fill=fill)
        draw.rectangle([x0+r,y0,x1-r,y1], fill=fill)
        draw.rectangle([x0,y0+r,x1,y1-r], fill=fill)
    if outline:
        draw.arc([x0,y0,x0+2*r,y0+2*r], 180, 270, fill=outline, width=lw)
        draw.arc([x1-2*r,y0,x1,y0+2*r], 270, 360, fill=outline, width=lw)
        draw.arc([x0,y1-2*r,x0+2*r,y1],  90, 180, fill=outline, width=lw)
        draw.arc([x1-2*r,y1-2*r,x1,y1],   0,  90, fill=outline, width=lw)
        draw.line([x0+r,y0,x1-r,y0], fill=outline, width=lw)
        draw.line([x0+r,y1,x1-r,y1], fill=outline, width=lw)
        draw.line([x0,y0+r,x0,y1-r], fill=outline, width=lw)
        draw.line([x1,y0+r,x1,y1-r], fill=outline, width=lw)

def _dot(draw, cx, cy, r, fill):
    draw.ellipse([cx-r,cy-r,cx+r,cy+r], fill=fill)

_L = {
    "ru": {
        "title":    "Finance AI",
        "subtitle": "Ежедневный отчёт",
        "balance":  "Общий баланс",
        "income":   "Доходы за день",
        "expense":  "Расходы за день",
        "recv":     "Получено долгов",
        "given":    "Выдано долгов",
        "plus":     "Сегодня в плюсе",
        "minus":    "Сегодня в минусе",
        "zero":     "Без движений сегодня",
        "net":      "Итог дня",
        "footer":   "Finance AI Bot",
        "months":   ["","января","февраля","марта","апреля","мая","июня",
                     "июля","августа","сентября","октября","ноября","декабря"],
        "days":     ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"],
    },
    "uz": {
        "title":    "Finance AI",
        "subtitle": "Kunlik hisobot",
        "balance":  "Umumiy balans",
        "income":   "Kunlik daromad",
        "expense":  "Kunlik xarajat",
        "recv":     "Olingan qarzlar",
        "given":    "Berilgan qarzlar",
        "plus":     "Bugun plyusda",
        "minus":    "Bugun minusda",
        "zero":     "Bugun harakat yo'q",
        "net":      "Kun yakuni",
        "footer":   "Finance AI Bot",
        "months":   ["","yanvar","fevral","mart","aprel","may","iyun",
                     "iyul","avgust","sentabr","oktabr","noyabr","dekabr"],
        "days":     ["Du","Se","Ch","Pa","Ju","Sh","Ya"],
    },
}

def generate_daily_report_image(stats: dict, lang: str = "ru") -> bytes:
    from PIL import Image, ImageDraw

    L   = _L.get(lang, _L["ru"])
    now: datetime = stats["date"]
    PAD = 40
    CW  = W - PAD * 2          # 640

    img = Image.new("RGB", (W, H))
    _gradient(img)
    _glow(img, 120, 200, 300, ACCENT, 22)
    _glow(img, W-100, H-200, 250, GREEN, 18)
    draw = ImageDraw.Draw(img)

    # Шрифты
    fT  = _font(30, bold=True)   # заголовок Finance AI
    fS  = _font(17)              # подзаголовок / мелкий текст
    fD  = _font(22, bold=True)   # дата
    fDw = _font(17)              # день недели
    fBL = _font(16)              # лейбл баланса
    fBV = _font(54, bold=True)   # значение баланса
    fCL = _font(15)              # лейбл карточки
    fCV = _font(36, bold=True)   # значение карточки
    fCU = _font(13)              # «UZS» под суммой
    fNL = _font(15)              # лейбл итога
    fNV = _font(30, bold=True)   # значение итога
    fF  = _font(14)              # футер

    y = 44

    # ── ХЕДЕР ──────────────────────────────────────────────────────────────
    _dot(draw, PAD + 9, y + 15, 7, ACCENT)
    draw.text((PAD + 24, y), L["title"], font=fT, fill=WHITE)
    draw.text((PAD + 24, y + 36), L["subtitle"], font=fS, fill=GRAY2)

    date_str = f"{now.day} {L['months'][now.month]} {now.year}"
    day_str  = L["days"][now.weekday()]
    draw.text((W - PAD, y + 2),  day_str,  font=fDw, fill=GRAY2,  anchor="ra")
    draw.text((W - PAD, y + 22), date_str, font=fD,  fill=GRAY1,  anchor="ra")

    y += 82
    draw.line([(PAD, y), (W-PAD, y)], fill=LINE, width=1)
    y += 30

    # ── БАЛАНС ─────────────────────────────────────────────────────────────
    bal = stats["balance"]
    b_color = GREEN if bal >= 0 else RED
    b_dim   = GREEN_D if bal >= 0 else RED_D
    BALH    = 130

    _rr(draw, PAD, y, W-PAD, y+BALH, 22, fill=CARD)
    # Цветная левая полоса
    draw.rectangle([PAD, y+22, PAD+5, y+BALH-22], fill=b_color)

    draw.text((PAD+22, y+18), L["balance"], font=fBL, fill=GRAY2)
    sign = "+" if bal > 0 else ("" if bal == 0 else "−")
    draw.text((PAD+22, y+44), f"{sign}{_fmt(abs(bal))} UZS", font=fBV, fill=b_color)

    y += BALH + 28

    # ── 4 КАРТОЧКИ 2×2 ─────────────────────────────────────────────────────
    GAP  = 16
    CW2  = (CW - GAP) // 2     # ~312
    CH   = 128                  # высота одной карточки

    items = [
        # (ключ лейбла, значение, цвет текста, цвет фона, col, row)
        ("income",  stats["income"],   GREEN, GREEN_D, 0, 0),
        ("expense", stats["expense"],  RED,   RED_D,   1, 0),
        ("recv",    stats["received"], BLUE,  BLUE_D,  0, 1),
        ("given",   stats["given"],    GOLD,  GOLD_D,  1, 1),
    ]

    for key, val, color, dim, col, row in items:
        cx = PAD + col * (CW2 + GAP)
        cy = y   + row * (CH  + GAP)

        # Карточка
        _rr(draw, cx, cy, cx+CW2, cy+CH, 18, fill=CARD2)

        # Цветная верхняя полоска
        draw.rectangle([cx, cy, cx+CW2, cy+4], fill=color)

        # Маленький цветной кружок перед лейблом
        _dot(draw, cx+20, cy+30, 5, color)

        # Лейбл
        draw.text((cx+34, cy+22), L[key], font=fCL, fill=GRAY2)

        # Сумма — центрирована вертикально в нижней части карточки
        draw.text((cx+20, cy+52), _fmt(val), font=fCV, fill=color)

        # «UZS» — сразу под суммой, маленький
        draw.text((cx+20, cy+100), "UZS", font=fCU, fill=GRAY3)

    y += 2*(CH+GAP) + 12

    # ── ПРОГРЕСС-БАР ───────────────────────────────────────────────────────
    draw.line([(PAD, y), (W-PAD, y)], fill=LINE, width=1)
    y += 18

    total = stats["income"] + stats["expense"]
    if total > 0:
        BAR_H = 10
        BAR_R = BAR_H // 2
        _rr(draw, PAD, y, PAD+CW, y+BAR_H, BAR_R, fill=GRAY3)

        iw = max(BAR_R*2+2, int(CW * stats["income"] / total))
        ew = max(BAR_R*2+2, int(CW * stats["expense"] / total))
        _rr(draw, PAD, y, PAD+iw, y+BAR_H, BAR_R, fill=GREEN)
        _rr(draw, PAD+CW-ew, y, PAD+CW, y+BAR_H, BAR_R, fill=RED)

        y += BAR_H + 12
        ip = int(stats["income"]/total*100)
        ep = 100 - ip
        draw.text((PAD, y), f"{L['income'].split()[0]}  {ip}%", font=fS, fill=GREEN)
        draw.text((W-PAD, y), f"{ep}%  {L['expense'].split()[0]}", font=fS, fill=RED, anchor="ra")
        y += 36
    else:
        y += 14

    # ── ИТОГ ДНЯ ───────────────────────────────────────────────────────────
    draw.line([(PAD, y), (W-PAD, y)], fill=LINE, width=1)
    y += 18

    net = stats["income"] - stats["expense"]
    if net > 0:
        nc, nb, nl, nv = GREEN, GREEN_D, L["plus"],  f"+ {_fmt(net)} UZS"
    elif net < 0:
        nc, nb, nl, nv = RED,   RED_D,   L["minus"], f"− {_fmt(abs(net))} UZS"
    else:
        nc, nb, nl, nv = GRAY2, CARD2,   L["zero"],  "0 UZS"

    NET_H = 92
    _rr(draw, PAD, y, W-PAD, y+NET_H, 18, fill=CARD2)
    draw.rectangle([PAD, y+18, PAD+5, y+NET_H-18], fill=nc)
    draw.text((PAD+22, y+14), nl, font=fNL, fill=GRAY2)
    draw.text((PAD+22, y+40), nv, font=fNV, fill=nc)

    y += NET_H + 28

    # ── ФУТЕР ──────────────────────────────────────────────────────────────
    draw.line([(PAD, y), (W-PAD, y)], fill=LINE, width=1)
    y += 16
    _dot(draw, W//2 - 58, y+8, 3, ACCENT)
    draw.text((W//2 - 48, y+2), L["footer"], font=fF, fill=GRAY3)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True, dpi=(144, 144))
    buf.seek(0)
    return buf.read()


async def _get_daily_stats(telegram_id: int, session: AsyncSession) -> dict:
    now = now_tashkent()
    d0  = now.replace(hour=0, minute=0, second=0, microsecond=0)
    d1  = now.replace(hour=23, minute=59, second=59, microsecond=999999)
    rows = (await session.execute(
        select(Transaction.type, Transaction.source, Transaction.amount)
        .where(Transaction.user_id==telegram_id, Transaction.is_active==True,
               Transaction.date>=d0, Transaction.date<=d1)
    )).all()
    income = expense = received = given = 0.0
    for row in rows:
        amt = float(row.amount); src = row.source or ""
        if src == "debt_given":                    given    += amt
        elif src in ("debt_returned","debt_paid"): received += amt
        elif src == "debt_taken":                  income   += amt
        elif row.type == TransactionType.INCOME:   income   += amt
        elif row.type == TransactionType.EXPENSE:  expense  += amt
    all_rows = (await session.execute(
        select(Transaction.type, Transaction.source, func.sum(Transaction.amount).label("total"))
        .where(Transaction.user_id==telegram_id, Transaction.is_active==True)
        .group_by(Transaction.type, Transaction.source)
    )).all()
    ti = te = 0.0
    for r in all_rows:
        if (r.source or "") in AUTO_SOURCES: continue
        amt = float(r.total or 0)
        if r.type == TransactionType.INCOME:  ti += amt
        elif r.type == TransactionType.EXPENSE: te += amt
    return {"income":income,"expense":expense,"received":received,
            "given":given,"balance":ti-te,"date":now}


async def build_daily_report(telegram_id: int, session: AsyncSession) -> Optional[bytes]:
    from db.models.user import User as UserModel
    lang = (await session.execute(
        select(UserModel.lang).where(UserModel.telegram_id==telegram_id)
    )).scalar_one_or_none() or "ru"
    stats = await _get_daily_stats(telegram_id, session)
    return generate_daily_report_image(stats, lang=lang)
