import requests
import time
import random
import os
import json
import re
import io
import base64
import sys
import traceback
import unicodedata
from datetime import datetime, timezone
from email.utils import format_datetime
from PIL import Image

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_PROXY = os.getenv("GEMINI_PROXY", "")
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "")
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "")
SITE_URL = os.getenv("SITE_URL", "https://link-in-git.github.io/zen-money/").rstrip("/") + "/"
ZEN_VERIFY = os.getenv("ZEN_VERIFY_META", "")
N_ARTICLES = int(os.getenv("N_ARTICLES", "1"))
DATA_DIR = "data"
SITE_DIR = "docs"
DRAFT_DIR = "drafts"

SCHEDULE = [("Пн", 19), ("Ср", 19), ("Пт", 19), ("Сб", 11), ("Вс", 11), ("Вт", 8), ("Чт", 8)]

RUBRICS = [
    {"id": "zhkh", "name": "Квитанция по строкам",
     "bonus": "таблица: строка квитанции / можно ли уменьшить / как", "question": "какая строка у вас самая обидная и какая сумма"},
    {"id": "cashback", "name": "Настройка, на которой теряете",
     "bonus": "чек-лист: 5 настроек, которые стоит проверить", "question": "сколько кэшбэка вы реально получаете в месяц"},
    {"id": "wasnow", "name": "Было/стало",
     "bonus": "таблица: что подорожало сильнее / что подешевело / почему", "question": "что по цене удивило вас больше всего"},
    {"id": "myth", "name": "Миф vs факт о деньгах",
     "bonus": "таблица: миф / почему не работает / что делать вместо", "question": "какому мифу о деньгах вы верили"},
    {"id": "subscribe", "name": "Забытая подписка",
     "bonus": "чек-лист: где искать забытые подписки", "question": "какую забытую подписку вы нашли и на сколько"},
    {"id": "experiment", "name": "Эксперимент экономии",
     "bonus": "таблица расчёта с допущениями", "question": "сколько у вас уходит на доставку в месяц"},
    {"id": "tariff", "name": "Тариф, за который переплачиваете",
     "bonus": "чек-лист: что проверить в тарифе перед сменой", "question": "сколько вы платите за связь и довольны ли"},
]

SUBTOPICS = {
    "zhkh": ["перерасчёт при отсутствии дома", "ОДН и общедомовые нужды", "капремонт: законно ли не платить",
             "счётчики vs норматив", "льготы и субсидии, которые не оформляют", "почему зимой сумма больше"],
    "cashback": ["категории кэшбэка, которые не выбраны", "кэшбэк рублями vs баллами", "лимиты и округление кэшбэка",
                 "кэшбэк по QR vs картой", "партнёрские предложения, которые сгорают"],
    "wasnow": ["продуктовая корзина", "коммунальные привычки", "транспорт и проезд", "связь и интернет", "одежда и обувь"],
    "myth": ["выключать свет невыгодно", "копить мелкие купюры дома", "кэшбэк — это обман",
             "досрочное погашение всегда выгодно", "самая дешёвая цена = лучшая покупка"],
    "subscribe": ["пробные периоды", "годовые подписки со скидкой", "подписки в экосистемах", "автопродление после акции"],
    "experiment": ["готовить дома vs доставка", "кофе дома vs кофейня", "обеды на работу vs кафе", "заморозка vs свежее"],
    "tariff": ["пакеты минут, которые не тратятся", "опции, подключённые по умолчанию", "смена тарифа раз в год",
               "домашний интернет vs мобильный"],
}

PROMPT_TEMPLATE = """Ты — автор канала Дзен «Деньги по-домашнему». Пиши статью, которую дочитывают, комментируют и ради которой подписываются.
РУБРИКА: __RUBRIC__
УГОЛ ТЕМЫ (конкретный, не общий): __ANGLE__
ТРЕБОВАНИЯ:
- Тело 3000-5000 знаков. Лид-хук с конфликтом/цифрой; обещание бонуса в конце; 4-6 блоков, каждый начинается с подзаголовка (отдельная строка без точки в конце); короткие абзацы.
- БОНУС в конце: __BONUS__ (таблица markdown).
- ВОПРОС для комментариев: __QUESTION__ (приглашает делиться своим).
- КРЮЧОК серии: «В следующем разборе — …» + мягкий призыв подписаться.
- ПРАВДИВОСТЬ: без выдуманных исследований/институтов/точных тарифов и цен; где зависит от региона/банка — «сверьте со своим»; допущения расчётов указывай явно.
- ЯЗЫК: чистый русский, без опечаток и транслитераций, без звёздочек и решёток кроме таблиц и строк-подзаголовков.
- Не повторяй недавние темы и углы: __RECENT__
Вывод строго по маркерам:
ЗАГОЛОВОК: [до 80 симв]
ЛИД: [1-2 предложения]
ТЕЛО: [блоки]
БОНУС: [таблица markdown]
ВОПРОС: [строка]
КРЮЧОК: [строка]
ТЕГИ: [5-7 через запятую]
"""

EXPAND_PROMPT = """Расширь тело статьи до 3000-4500 знаков, сохранив структуру и правдивость. Верни ТОЛЬКО тело.
__BODY__
"""

PROOF_PROMPT = """Ты — корректор. Исправь опечатки, транслитерации, искажённые слова и артефакты. Сохрани структуру. Верни исправленный текст без пояснений.
__TEXT__
"""

HERO_PROMPT = ("Clean editorial illustration for a personal-finance article about: __TOPIC__. "
               "Modern, warm, relatable everyday scene, soft light, no people faces close-up, "
               "ABSOLUTELY NO TEXT, NO LETTERS, NO NUMBERS, NO LABELS, NO WATERMARK.")

STOP = {"когда", "потому", "который", "которая", "которые", "если", "только", "очень", "просто", "будто",
        "этого", "этой", "этих", "этим", "тому", "чем", "чему", "чего", "тогда", "теперь", "здесь", "там",
        "тут", "вот", "даже", "лишь", "почти", "совсем", "вообще", "конечно", "например", "такой", "такая",
        "такое", "такие", "один", "одна", "одно", "все", "всех", "всем", "нами", "вами", "ними", "меня",
        "тебя", "себя", "него", "неё", "них", "нам", "вам", "мне", "тебе", "себе", "тобой", "собой", "уже",
        "ещё", "никогда", "всегда", "каждый", "свой", "своя", "свои", "своё"}


def _session():
    s = requests.Session()
    s.headers.update({"x-goog-api-key": GEMINI_API_KEY})
    if GEMINI_PROXY:
        s.proxies = {"http": GEMINI_PROXY, "https": GEMINI_PROXY}
    return s


def ask(prompt, temp=0.7):
    s = _session()
    for model in GEMINI_MODELS:
        for attempt in range(1, 3):
            try:
                r = s.post("https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent",
                           json={"contents": [{"parts": [{"text": prompt}]}],
                                 "generationConfig": {"temperature": temp, "maxOutputTokens": 8000}},
                           timeout=(15, 300))
            except requests.exceptions.Timeout:
                break
            if r.status_code == 404:
                break
            if r.status_code in (429, 503):
                time.sleep(25)
                continue
            if r.status_code != 200:
                print("ERR", model, r.status_code, r.text[:200])
                break
            c = r.json().get("candidates") or []
            if not c:
                break
            parts = c[0].get("content", {}).get("parts", [])
            t = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if t:
                return t
            break
    raise RuntimeError("no model answered")


def _clean(s):
    s = (s or "").replace("**", "").replace("`", "")
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Mn", "Cf", "Co") and not (0x1D00 <= ord(ch) <= 0x1D7F))
    return "\n".join(ln.rstrip() for ln in s.split("\n")).strip()


def _tokens(s):
    return {w[:6] for w in re.findall(r"[а-яё]{4,}", (s or "").lower()) if w not in STOP}


def _fp(title, lead, body):
    return sorted(_tokens(title + " " + lead + " " + body[:400]))


def _contain(a, b):
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def too_similar(title, lead, body, arts):
    tl = title.lower()
    for a in arts:
        if tl and tl == a.get("title", "").lower():
            return True
    nt = _tokens(title + " " + lead + " " + body[:400])
    for a in arts:
        if _contain(nt, set(a.get("fp") or [])) >= 0.6:
            return True
    return False


def _extract(resp, marker, nexts):
    i = resp.find(marker)
    if i == -1:
        return ""
    start = i + len(marker)
    ends = [resp.find(m, start) for m in nexts]
    ends = [e for e in ends if e != -1]
    end = min(ends) if ends else len(resp)
    return _clean(resp[start:end])


def proof(text):
    try:
        return _clean(ask(PROOF_PROMPT.replace("__TEXT__", text), 0.2))
    except Exception:
        return text


def table_html(md):
    rows = [r for r in md.split("\n") if r.strip().startswith("|")]
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    cells = [c for c in cells if not all(set(x) <= set("-: ") for x in c)]
    if not cells:
        return "<p>" + md.replace("\n", "<br>") + "</p>"
    h = "<table><thead><tr>" + "".join("<th>" + c + "</th>" for c in cells[0]) + "</tr></thead><tbody>"
    for row in cells[1:]:
        h += "<tr>" + "".join("<td>" + c + "</td>" for c in row) + "</tr>"
    return h + "</tbody></table>"


def body_html(block):
    out = []
    for chunk in re.split(r"\n\s*\n", block):
        lines = [l for l in chunk.split("\n") if l.strip()]
        if not lines:
            continue
        first, rest = lines[0], lines[1:]
        if len(first) < 70 and not first.endswith((".", "!", "?", ":")) and rest:
            out.append("<h2>" + first + "</h2>")
            out += ["<p>" + l + "</p>" for l in rest]
        else:
            out += ["<p>" + l + "</p>" for l in lines]
    return "\n".join(out)


def img_gemini(prompt):
    s = _session()
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + GEMINI_IMAGE_MODEL + ":generateContent"
    for attempt in range(1, 4):
        try:
            r = s.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=(15, 240))
            if r.status_code in (429, 503):
                time.sleep(30)
                continue
            if r.status_code == 404:
                return None
            if r.status_code != 200:
                time.sleep(3 * attempt)
                continue
            for cand in r.json().get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        return Image.open(io.BytesIO(base64.b64decode(inline["data"]))).convert("RGB")
            time.sleep(3 * attempt)
        except Exception:
            time.sleep(3 * attempt)
    return None


def img_cf(prompt):
    if not CF_ACCOUNT_ID or not CF_API_TOKEN:
        return None
    url = "https://api.cloudflare.com/client/v4/accounts/" + CF_ACCOUNT_ID + "/ai/run/@cf/black-forest-labs/flux-1-schnell"
    s = requests.Session()
    s.headers.update({"Authorization": "Bearer " + CF_API_TOKEN})
    for attempt in range(1, 3):
        try:
            r = s.post(url, json={"prompt": prompt}, timeout=(10, 180))
            if r.status_code != 200:
                time.sleep(2 * attempt)
                continue
            ct = r.headers.get("Content-Type", "")
            data = None
            if "json" in ct:
                res = r.json().get("result", {})
                b64 = res.get("image") if isinstance(res, dict) else res
                if b64:
                    data = base64.b64decode(b64)
            elif "image" in ct:
                data = r.content
            if data:
                return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception:
            time.sleep(3 * attempt)
    return None


def make_hero(topic, path):
    try:
        p = HERO_PROMPT.replace("__TOPIC__", topic)
        im = img_gemini(p) or img_cf(p)
        if im is None:
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        im.save(path, format="JPEG", quality=90)
        return True
    except Exception as e:
        print("hero err", e)
        return False


def pick_angle(rubric_id, arts):
    used = {a.get("angle", "") for a in arts}
    pool = SUBTOPICS.get(rubric_id, [])
    unused = [s for s in pool if s not in used]
    if unused:
        return random.choice(unused)
    return random.choice(pool) if pool else rubric_id


def generate(rubric, arts):
    recent = [a["title"] + " [" + a.get("angle", "") + "]" for a in arts[-8:]]
    for attempt in range(1, 6):
        angle = pick_angle(rubric["id"], arts)
        prompt = (PROMPT_TEMPLATE.replace("__RUBRIC__", rubric["name"]).replace("__ANGLE__", angle)
                  .replace("__BONUS__", rubric["bonus"]).replace("__QUESTION__", rubric["question"])
                  .replace("__RECENT__", "; ".join(recent) or "нет"))
        try:
            resp = ask(prompt)
        except Exception as e:
            print("gen err", attempt, e)
            time.sleep(3 * attempt)
            continue
        m = ["ЗАГОЛОВОК:", "ЛИД:", "ТЕЛО:", "БОНУС:", "ВОПРОС:", "КРЮЧОК:", "ТЕГИ:"]
        title = _extract(resp, m[0], m[1:])
        lead = _extract(resp, m[1], m[2:])
        body = _extract(resp, m[2], m[3:])
        bonus = _extract(resp, m[3], m[4:])
        question = _extract(resp, m[4], m[5:])
        hook = _extract(resp, m[5], m[6:])
        tags = _extract(resp, m[6], [])
        if not title or not body:
            print("attempt", attempt, "bad structure")
            continue
        if len(body) < 3000:
            body = _clean(ask(EXPAND_PROMPT.replace("__BODY__", body), 0.6))
        body = proof(body)
        title = proof(title).split("\n")[0][:90]
        if too_similar(title, lead, body, arts):
            print("attempt", attempt, "duplicate, retry")
            continue
        return {"title": title, "lead": lead, "body": body, "bonus": bonus,
                "question": question, "hook": hook, "tags": tags,
                "rubric": rubric["id"], "angle": angle, "fp": _fp(title, lead, body)}
    return None


def page_html(a, img_rel):
    img = ("<p><img src='" + img_rel + "' alt='' style='max-width:100%'></p>") if img_rel else ""
    return ("<!doctype html><html><head><meta charset='utf-8'>" + ZEN_VERIFY + "<title>" + a["title"] + "</title></head><body>"
            + "<h1>" + a["title"] + "</h1>" + img
            + "<p><em>" + a["lead"] + "</em></p>"
            + body_html(a["body"])
            + "<h2>Бонус: заберите себе</h2>" + table_html(a["bonus"])
            + "<p><strong>" + a["question"] + "</strong></p>"
            + "<p>" + a["hook"] + "</p>"
            + "<p>Теги: " + a["tags"] + "</p>"
            + "</body></html>")


def rebuild_site(arts):
    os.makedirs(SITE_DIR + "/articles", exist_ok=True)
    os.makedirs(SITE_DIR + "/img", exist_ok=True)
    with open(SITE_DIR + "/.nojekyll", "w") as f:
        f.write("")
    items = []
    for a in arts:
        link = SITE_URL + "articles/" + a["file"]
        img_url = SITE_URL + "img/" + a["img"] if a.get("img") else ""
        enclosure = ("<enclosure url='" + img_url + "' type='image/jpeg' length='0'/>") if img_url else ""
        inner = (body_html(a["body"]) + "<h2>Бонус: заберите себе</h2>" + table_html(a["bonus"])
                 + "<p><strong>" + a["question"] + "</strong></p><p>" + a["hook"] + "</p>")
        items.append("<item><title>" + a["title"] + "</title><link>" + link + "</link>"
                     + "<guid isPermaLink='true'>" + link + "</guid>"
                     + "<pubDate>" + a["pub"] + "</pubDate>"
                     + enclosure
                     + "<content:encoded><![CDATA[" + inner + "]]></content:encoded></item>")
    rss = ("<?xml version='1.0' encoding='UTF-8'?>"
           "<rss version='2.0' xmlns:content='http://purl.org/rss/1.0/modules/content/' xmlns:atom='http://www.w3.org/2005/Atom'>"
           "<channel><title>Деньги по-домашнему</title><link>" + SITE_URL + "</link>"
           "<description>Практичные разборы денег и быта</description>"
           "<atom:link href='" + SITE_URL + "rss.xml' rel='self' type='application/rss+xml'/>"
           + "".join(items) + "</channel></rss>")
    with open(SITE_DIR + "/rss.xml", "w", encoding="utf-8") as f:
        f.write(rss)
    listing = "".join("<li><a href='articles/" + a["file"] + "'>" + a["title"] + "</a></li>" for a in reversed(arts))
    with open(SITE_DIR + "/index.html", "w", encoding="utf-8") as f:
        f.write("<!doctype html><html><head><meta charset='utf-8'>" + ZEN_VERIFY + "<title>Деньги по-домашнему</title></head><body>"
                "<h1>Деньги по-домашнему</h1><ul>" + listing + "</ul>"
                "<p><a href='rss.xml'>RSS</a></p></body></html>")


def load_arts():
    path = DATA_DIR + "/articles.json"
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        print("WARN: articles.json повреждён, начинаю с нуля:", e)
        return []


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(DRAFT_DIR, exist_ok=True)
    os.makedirs(SITE_DIR, exist_ok=True)
    os.makedirs(SITE_DIR + "/articles", exist_ok=True)
    os.makedirs(SITE_DIR + "/img", exist_ok=True)
    arts = load_arts()
    for a in arts:
        a.setdefault("fp", _fp(a.get("title", ""), a.get("lead", ""), a.get("body", "")))
    plan = []
    for k in range(N_ARTICLES):
        idx = len(arts) + 1
        rubric = RUBRICS[(idx - 1) % len(RUBRICS)]
        day, hour = SCHEDULE[(idx - 1) % len(SCHEDULE)]
        try:
            a = generate(rubric, arts)
            if not a:
                print("skip", idx, "no unique article")
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", a["title"].lower())[:40].strip("-") or ("art-" + str(idx))
            fname = f"{idx:02d}_{slug}.html"
            imgname = f"{idx:02d}_{slug}.jpg"
            has_img = make_hero(rubric["name"] + ": " + a["angle"], SITE_DIR + "/img/" + imgname)
            a.update({"idx": idx, "file": fname, "img": imgname if has_img else "",
                      "pub": format_datetime(datetime.now(timezone.utc))})
            with open(SITE_DIR + "/articles/" + fname, "w", encoding="utf-8") as f:
                f.write(page_html(a, "../img/" + imgname if has_img else ""))
            md = ("# " + a["title"] + "\n\n" + a["lead"] + "\n\n" + a["body"]
                  + "\n\n## Бонус\n\n" + a["bonus"] + "\n\n**" + a["question"] + "**\n\n" + a["hook"] + "\n")
            with open(DRAFT_DIR + f"/{idx:02d}_{slug}.md", "w", encoding="utf-8") as f:
                f.write(md)
            arts.append(a)
            plan.append({"file": fname, "title": a["title"], "day": day, "hour_msk": hour})
            print("OK", idx, a["title"], "| угол:", a["angle"])
        except Exception as e:
            print("ARTICLE FAIL", idx, e)
            traceback.print_exc()
            continue
        time.sleep(2)
    try:
        with open(DATA_DIR + "/articles.json", "w", encoding="utf-8") as f:
            json.dump(arts, f, ensure_ascii=False)
        rebuild_site(arts)
        with open(DRAFT_DIR + "/plan.json", "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("SITE FAIL", e)
        traceback.print_exc()
    print("Готово. Всего статей:", len(arts))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("FATAL", e)
        traceback.print_exc()
        sys.exit(1)
