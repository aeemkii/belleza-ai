import asyncio
import logging
import json
import re
import os
import hashlib
import io
from datetime import datetime
from typing import Dict, Any, Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery, FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

# Новая библиотека Gemini
import google.genai as genai
from google.genai import types as genai_types
from PIL import Image
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = "8609805324:AAHmaHJfblr4k94yeDITSNWVIwrtAhA1gC4"
GEMINI_API_KEY = "AIzaSyCa7Pin35WopSLHqDfveV6RXnmmz-fnQ_U"
ADMIN_ID = 6872530752

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY не найден")
if not ADMIN_ID:
    raise ValueError("ADMIN_ID не найден")

# Настройка новой библиотеки Gemini
client = genai.Client(api_key=GEMINI_API_KEY)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

ADMIN_CHAT_ID = ADMIN_ID
QR_CODE_PATH = "qr_code.jpg"

# ==================== ПАПКИ ДЛЯ ФАЙЛОВ ====================
PHOTOS_DIR = "user_photos"
RECEIPTS_DIR = "receipts"
SKIN_QUESTIONS_DIR = "skin_questions"

for dir_path in [PHOTOS_DIR, RECEIPTS_DIR, SKIN_QUESTIONS_DIR]:
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
        logger.info(f"✅ Создана папка: {dir_path}")

users_db: Dict[int, Dict[str, Any]] = {}

def get_user_data(user_id: int) -> Dict[str, Any]:
    if user_id not in users_db:
        users_db[user_id] = {
            "paid": False,
            "premium_type": None,
            "gender": None,
            "age_group": None,
            "analysis_history": [],
            "chat_history": [],
            "pending_analysis": None,
            "skin_analysis": None,
            "photos": [],
            "skin_questions_answers": {},
            "consent_given": False
        }
    return users_db[user_id]

def is_user_paid(user_id: int) -> bool:
    return get_user_data(user_id)["paid"]

def mark_user_paid(user_id: int, premium_type: str = "face"):
    user_data = get_user_data(user_id)
    user_data["paid"] = True
    user_data["premium_type"] = premium_type
    if user_data.get("pending_analysis"):
        return user_data["pending_analysis"]
    return None

def save_analysis(user_id: int, analysis: dict, photo_hash: str, photo_path: str = None):
    users_db[user_id]["analysis_history"].append({
        "photo_hash": photo_hash,
        "photo_path": photo_path,
        "analysis": analysis,
        "date": datetime.now().isoformat()
    })
    if len(users_db[user_id]["analysis_history"]) > 5:
        users_db[user_id]["analysis_history"] = users_db[user_id]["analysis_history"][-5:]

def get_cached_analysis(user_id: int, photo_hash: str) -> Optional[dict]:
    user_data = get_user_data(user_id)
    for item in user_data["analysis_history"]:
        if item["photo_hash"] == photo_hash:
            return item["analysis"]
    return None

def add_to_chat_history(user_id: int, role: str, message: str):
    user_data = get_user_data(user_id)
    user_data["chat_history"].append({
        "role": role,
        "message": message,
        "date": datetime.now().isoformat()
    })
    if len(user_data["chat_history"]) > 10:
        user_data["chat_history"] = user_data["chat_history"][-5:]

class BeautyAnalysis(StatesGroup):
    waiting_for_gender = State()
    waiting_for_age = State()
    waiting_for_photo = State()
    processing_photo = State()
    free_chat = State()
    waiting_for_receipt = State()
    choosing_premium_type = State()
    skin_consent = State()
    skin_question_1 = State()
    skin_question_2 = State()
    skin_question_3 = State()
    skin_question_4 = State()
    skin_question_5 = State()

async def gemini_analyze_face(photo_bytes: bytes, gender: str, age_group: str) -> dict:
    try:
        # Загружаем изображение
        image = Image.open(io.BytesIO(photo_bytes))
        
        # Сохраняем временно для отправки
        temp_path = "temp_photo.jpg"
        image.save(temp_path)
        
        # Загружаем в Gemini
        uploaded_file = client.files.upload(file=temp_path)
        
        prompt = f"""Ты — профессиональный имидж-аналитик, стилист и эксперт по внешности.
        
Проанализируй фото человека (пол: {gender}, возрастная группа: {age_group}) и верни ТОЛЬКО JSON.

Формат ответа (строго JSON, без пояснений):
{{
    "face_analysis": {{
        "shape": "форма лица (овал/круг/квадрат/сердце/прямоугольник)",
        "korean_animal_type": "тип по корейскому стандарту (лиса/кошка/собака/зайка/олень/медведь)",
        "key_features": ["черта1", "черта2", "черта3", "черта4"],
        "vibe": "основная энергетика",
        "associations": ["ассоциация1", "ассоциация2", "ассоциация3"]
    }},
    "archetypes": {{
        "main": {{
            "name": "главный архетип (Драматик/Натурал/Гамин/Романтик/Классик)",
            "desc": "описание",
            "energy": "энергия архетипа"
        }}
    }},
    "color_type": "цветотип (зима/весна/лето/осень)",
    "makeup": {{
        "accent_zones": ["зона1", "зона2"],
        "recommended_techniques": ["техника1", "техника2", "техника3"],
        "colors": ["цвет1", "цвет2", "цвет3", "цвет4"],
        "product_shades": ["оттенок помады", "оттенок тона", "оттенок теней"]
    }},
    "style": {{
        "clothes_examples": ["образ1", "образ2", "образ3"],
        "style_description": "описание подходящего стиля"
    }},
    "social_media": {{
        "esthetic": "название эстетики",
        "esthetic_desc": "описание",
        "reels_tips": ["совет1", "совет2", "совет3"]
    }}
}}

Анализируй РЕАЛЬНЫЕ черты лица на фото."""
        
        response = client.models.generate_content(
            model='gemini-1.5-pro',
            contents=[prompt, uploaded_file]
        )
        
        # Удаляем временный файл
        os.remove(temp_path)
        
        json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
        if json_match:
            analysis = json.loads(json_match.group())
            analysis["gender"] = gender
            analysis["age_group"] = age_group
            analysis["analysis_date"] = datetime.now().isoformat()
            return analysis
        else:
            raise ValueError("No JSON in response")
            
    except Exception as e:
        logger.error(f"Ошибка при анализе фото: {e}")
        return generate_fallback_analysis(gender, age_group)

async def gemini_analyze_skin(answers: dict, gender: str, age_group: str) -> dict:
    try:
        prompt = f"""Ты — профессиональный косметолог и дерматолог с 20-летним опытом.
        
На основе ответов пользователя (пол: {gender}, возраст: {age_group}) составь индивидуальный план ухода.

Ответы пользователя:
{json.dumps(answers, indent=2, ensure_ascii=False)}

Верни ТОЛЬКО JSON с рекомендациями по уходу:

{{
    "skin_type": "тип кожи (сухая/жирная/комбинированная/нормальная/чувствительная)",
    "concerns": ["проблема1", "проблема2", "проблема3"],
    "routine": {{
        "morning": ["шаг1", "шаг2", "шаг3"],
        "evening": ["шаг1", "шаг2", "шаг3"],
        "weekly": ["процедура1", "процедура2"]
    }},
    "acids": {{
        "recommended": ["кислота1", "кислота2"],
        "how_to_use": "инструкция по применению кислот",
        "caution": "предостережения"
    }},
    "products": {{
        "cleanser": "рекомендуемое очищение",
        "toner": "рекомендуемый тонер",
        "serum": "рекомендуемая сыворотка",
        "moisturizer": "рекомендуемый крем",
        "sunscreen": "рекомендуемый SPF",
        "acids_products": ["продукт с кислотой1", "продукт с кислотой2"]
    }},
    "ingredients_to_look_for": ["ингредиент1", "ингредиент2", "ингредиент3"],
    "ingredients_to_avoid": ["ингредиент1", "ингредиент2"],
    "lifestyle_tips": ["совет1", "совет2", "совет3"],
    "disclaimer": "Это рекомендации на основе искусственного интеллекта, не заменяют консультацию специалиста. Перед использованием новых продуктов проконсультируйтесь с дерматологом."
}}

Важно: Добавь disclaimer об ответственности."""
        
        response = client.models.generate_content(
            model='gemini-1.5-pro',
            contents=prompt
        )
        
        json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
        if json_match:
            analysis = json.loads(json_match.group())
            analysis["answers"] = answers
            analysis["gender"] = gender
            analysis["age_group"] = age_group
            analysis["analysis_date"] = datetime.now().isoformat()
            return analysis
        else:
            raise ValueError("No JSON in response")
            
    except Exception as e:
        logger.error(f"Ошибка при анализе кожи: {e}")
        return generate_fallback_skin_analysis(gender, age_group)

async def gemini_chat_response(user_message: str, user_data: dict) -> str:
    try:
        gender_text = {
            "female": "девушка",
            "male": "парень",
            "unspecified": "человек"
        }.get(user_data.get("gender"), "человек")
        
        age_text = f", возраст {user_data.get('age_group', 'не указан')}" if user_data.get("age_group") else ""
        
        history_text = ""
        if user_data.get("chat_history"):
            last_messages = user_data["chat_history"][-5:]
            history = "\n".join([
                f"{msg['role']}: {msg['message']}" 
                for msg in last_messages
            ])
            history_text = f"\n\nИстория диалога:\n{history}"
        
        system_prompt = f"""Ты — BELLEZA AI, персональный AI-стилист и косметолог. 
        
Ты общаешься с {gender_text}{age_text}.

Отвечай как профессионал: конкретно, структурированно, с примерами.
Используй эмодзи. 

Premium доступны:
💎 Face Premium (299 сом) - анализ лица: корейский тип (животный), цветотип, архетипы (Драматик/Натурал/Гамин/Романтик/Классик), макияж, стиль
💎 Skin Premium (299 сом) - анализ кожи с подбором ухода (кислоты, продукты)
💎 Full Premium (499 сом) - всё вместе

Все рекомендации AI, требуют консультации специалиста.

Информация о пользователе: {gender_text}{age_text}{history_text}
"""
        
        response = client.models.generate_content(
            model='gemini-1.5-pro',
            contents=system_prompt + "\n\nВопрос пользователя: " + user_message
        )
        
        add_to_chat_history(user_data.get("user_id", 0), "user", user_message)
        add_to_chat_history(user_data.get("user_id", 0), "assistant", response.text)
        
        return response.text
        
    except Exception as e:
        logger.error(f"Gemini chat error: {e}")
        return "✨ Извини, сейчас небольшие технические сложности. Попробуй еще раз."

def generate_fallback_analysis(gender: str, age_group: str) -> dict:
    logger.warning(f"Используется fallback анализ для {gender}, {age_group}")
    
    base = {
        "female": {
            "face_analysis": {
                "shape": "овальное",
                "korean_animal_type": "кошка (cat)",
                "key_features": ["выразительные глаза", "гармоничные черты"],
                "vibe": "мягкая уверенность",
                "associations": ["утренний свет", "цветущий сад"]
            },
            "archetypes": {
                "main": {
                    "name": "Гамин",
                    "desc": "Твоя внешность сбалансирована",
                    "energy": "спокойствие"
                }
            },
            "color_type": "лето",
            "makeup": {
                "accent_zones": ["глаза"],
                "recommended_techniques": ["натуральный макияж"],
                "colors": ["бежевый", "розовый"],
                "product_shades": ["пудрово-розовая помада", "бежевый тональный", "персиковые тени"]
            },
            "style": {
                "clothes_examples": ["классика", "минимализм"],
                "style_description": "романтичный минимализм с акцентами"
            },
            "social_media": {
                "esthetic": "Clean",
                "esthetic_desc": "естественная эстетика",
                "reels_tips": ["дневной свет", "крупные планы"]
            }
        },
        "male": {
            "face_analysis": {
                "shape": "овальное",
                "korean_animal_type": "волк (wolf)",
                "key_features": ["четкие скулы", "волевой подбородок"],
                "vibe": "уверенность",
                "associations": ["горы", "крепкий кофе"]
            },
            "archetypes": {
                "main": {
                    "name": "Драматик",
                    "desc": "Транслируешь надежность",
                    "energy": "сила"
                }
            },
            "color_type": "зима",
            "makeup": {
                "accent_zones": ["брови"],
                "recommended_techniques": ["уход за кожей"],
                "colors": ["натуральные"],
                "product_shades": ["прозрачный гель для бровей", "матирующий крем"]
            },
            "style": {
                "clothes_examples": ["классика", "кэжуал"],
                "style_description": "сдержанная элегантность"
            },
            "social_media": {
                "esthetic": "Premium",
                "esthetic_desc": "сдержанная роскошь",
                "reels_tips": ["минимализм"]
            }
        }
    }
    
    result = base.get(gender, base["female"]).copy()
    result["gender"] = gender
    result["age_group"] = age_group
    result["analysis_date"] = datetime.now().isoformat()
    result["is_fallback"] = True
    return result

def generate_fallback_skin_analysis(gender: str, age_group: str) -> dict:
    return {
        "skin_type": "комбинированная",
        "concerns": ["увлажнение", "ровный тон"],
        "routine": {
            "morning": ["очищение", "тонер", "сыворотка", "крем", "spf"],
            "evening": ["двойное очищение", "тонер", "кислота", "крем"],
            "weekly": ["мягкий пилинг 1-2 раза", "увлажняющая маска"]
        },
        "acids": {
            "recommended": ["молочная кислота", "гиалуроновая кислота"],
            "how_to_use": "начинать с 1-2 раз в неделю, постепенно увеличивая",
            "caution": "избегать области вокруг глаз, использовать spf"
        },
        "products": {
            "cleanser": "мягкая пенка",
            "toner": "увлажняющий тонер",
            "serum": "сыворотка с гиалуроновой кислотой",
            "moisturizer": "легкий увлажняющий крем",
            "sunscreen": "spf 50+",
            "acids_products": ["тонер с молочной кислотой", "ночной пилинг"]
        },
        "ingredients_to_look_for": ["гиалуроновая кислота", "ниацинамид"],
        "ingredients_to_avoid": ["спирт", "сульфаты"],
        "lifestyle_tips": ["пить воду 2л", "спать 8 часов"],
        "disclaimer": "⚠️ Это рекомендации AI, не заменяют консультацию специалиста"
    }

def get_gender_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.add(types.KeyboardButton(text="👩 Женский"))
    builder.add(types.KeyboardButton(text="👨 Мужской"))
    builder.add(types.KeyboardButton(text="⚡ Не указывать"))
    builder.adjust(2, 1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

def get_age_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.add(types.KeyboardButton(text="📱 до 17 лет"))
    builder.add(types.KeyboardButton(text="🌟 17-35 лет"))
    builder.add(types.KeyboardButton(text="✨ 36-60 лет"))
    builder.add(types.KeyboardButton(text="👑 60+ лет"))
    builder.adjust(2, 2)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

def get_premium_type_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="💄 Face Premium (299сом) - Анализ лица",
        callback_data="premium_face"
    ))
    builder.add(types.InlineKeyboardButton(
        text="🧴 Skin Premium (299сом) - Уход за кожей",
        callback_data="premium_skin"
    ))
    builder.add(types.InlineKeyboardButton(
        text="👑 Full Premium (499сом) - Всё вместе",
        callback_data="premium_full"
    ))
    builder.add(types.InlineKeyboardButton(
        text="◀ Назад",
        callback_data="back_to_main"
    ))
    builder.adjust(1)
    return builder.as_markup()

def get_consent_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Я согласен(на)",
        callback_data="consent_yes"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Нет, вернуться",
        callback_data="back_to_main"
    ))
    builder.adjust(1)
    return builder.as_markup()

def get_skin_questions_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.add(types.KeyboardButton(text="✅ Да"))
    builder.add(types.KeyboardButton(text="❌ Нет"))
    builder.add(types.KeyboardButton(text="⏭ Пропустить"))
    builder.adjust(2, 1)
    return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

def get_start_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="🔍 Начать анализ внешности",
        callback_data="start_analysis"
    ))
    builder.add(types.InlineKeyboardButton(
        text="💎 Premium",
        callback_data="show_payment"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❓ Как это работает",
        callback_data="how_it_works"
    ))
    builder.add(types.InlineKeyboardButton(
        text="💬 Задать вопрос",
        callback_data="ask_question"
    ))
    builder.adjust(1)
    return builder.as_markup()

def get_payment_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="💳 Выбрать Premium",
        callback_data="choose_premium"
    ))
    builder.add(types.InlineKeyboardButton(
        text="✅ Я оплатил(а), отправить чек",
        callback_data="send_receipt"
    ))
    builder.add(types.InlineKeyboardButton(
        text="◀ На главную",
        callback_data="back_to_main"
    ))
    builder.adjust(1)
    return builder.as_markup()

def get_back_to_main_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="◀ В главное меню",
        callback_data="back_to_main"
    ))
    return builder.as_markup()

def get_after_analysis_keyboard(user_paid: bool = False):
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="🔄 Новый анализ",
        callback_data="start_analysis"
    ))
    if not user_paid:
        builder.add(types.InlineKeyboardButton(
            text="💎 Открыть Premium",
            callback_data="show_payment"
        ))
    builder.add(types.InlineKeyboardButton(
        text="💬 Задать вопрос",
        callback_data="ask_question"
    ))
    builder.add(types.InlineKeyboardButton(
        text="◀ В меню",
        callback_data="back_to_main"
    ))
    builder.adjust(1)
    return builder.as_markup()

def get_chat_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="◀ Выйти из чата",
        callback_data="back_to_main"
    ))
    return builder.as_markup()

def get_admin_approve_keyboard(user_id: int, premium_type: str):
    builder = InlineKeyboardBuilder()
    builder.add(types.InlineKeyboardButton(
        text="✅ Подтвердить оплату",
        callback_data=f"approve_{user_id}_{premium_type}"
    ))
    builder.add(types.InlineKeyboardButton(
        text="❌ Отклонить",
        callback_data=f"reject_{user_id}"
    ))
    builder.adjust(1)
    return builder.as_markup()

@dp.message(Command("testai"))
async def cmd_testai(message: Message):
    try:
        response = client.models.generate_content(
            model='gemini-1.5-pro',
            contents="Say hello in 3 words"
        )
        await message.answer(f"✅ Gemini работает! Ответ: {response.text}")
    except Exception as e:
        await message.answer(f"❌ Ошибка Gemini: {str(e)}")

@dp.message(Command("myphotos"))
async def cmd_myphotos(message: Message):
    user_id = message.from_user.id
    user_data = get_user_data(user_id)
    
    if not user_data.get("photos"):
        await message.answer("📸 У тебя пока нет сохраненных фото")
        return
    
    text = "📸 <b>Твои сохраненные фото:</b>\n\n"
    for i, photo_path in enumerate(user_data["photos"][-5:], 1):
        text += f"{i}. {os.path.basename(photo_path)}\n"
    
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("mystatus"))
async def cmd_status(message: Message):
    user_id = message.from_user.id
    user_data = get_user_data(user_id)
    
    premium_text = "❌ Нет"
    if user_data.get("paid"):
        premium_type = user_data.get("premium_type", "face")
        types_map = {"face": "Face 💄", "skin": "Skin 🧴", "full": "Full 👑"}
        premium_text = f"✅ Да ({types_map.get(premium_type, 'Face')})"
    
    status_text = (
        f"📊 <b>Твой статус:</b>\n\n"
        f"🆔 ID: {user_id}\n"
        f"💎 Premium: {premium_text}\n"
        f"👤 Пол: {user_data.get('gender', 'не указан')}\n"
        f"📅 Возраст: {user_data.get('age_group', 'не указан')}\n"
        f"📸 Анализов в истории: {len(user_data.get('analysis_history', []))}\n"
        f"📷 Сохранено фото: {len(user_data.get('photos', []))}\n"
    )
    
    if user_data.get("pending_analysis"):
        status_text += f"\n⏳ Есть сохраненный анализ для отправки после оплаты"
    if user_data.get("skin_analysis"):
        status_text += f"\n🧴 Есть анализ кожи"
    
    await message.answer(status_text, parse_mode="HTML")

@dp.message(Command("start"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    user_data = get_user_data(user_id)
    user_data["user_id"] = user_id
    
    welcome_text = (
        "✨ <b>BELLEZA AI — твой персональный AI-стилист и косметолог</b> ✨\n\n"
        "Я помогу тебе:\n"
        "• 🔍 Проанализировать внешность по фото\n"
        "• 🦊 Определить корейский тип лица (животный)\n"
        "• 🎨 Найти свой цветотип\n"
        "• 👗 Подобрать архетип (Драматик/Натурал/Гамин/Романтик/Классик)\n"
        "• 💄 Подобрать идеальный макияж и оттенки продуктов\n"
        "• 🧴 Составить индивидуальный уход за кожей (кислоты, продукты)\n\n"
        "👇 <b>Выбери действие:</b>"
    )
    await message.answer(welcome_text, reply_markup=get_start_keyboard(), parse_mode="HTML")

@dp.message(Command("premium"))
async def cmd_premium(message: Message):
    await show_payment_info(message)

@dp.callback_query(F.data == "start_analysis")
async def start_analysis(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "📝 <b>Шаг 1 из 3: Выбери свой пол</b>",
        parse_mode="HTML"
    )
    await callback.message.answer(
        "👇 Твой пол:",
        reply_markup=get_gender_keyboard()
    )
    await state.set_state(BeautyAnalysis.waiting_for_gender)
    await callback.answer()

@dp.callback_query(F.data == "ask_question")
async def ask_question(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "💬 <b>Режим AI-помощника</b>\n\n"
        "Задавай любые вопросы о красоте, стиле, макияже, уходе за кожей!",
        parse_mode="HTML",
        reply_markup=get_chat_keyboard()
    )
    await state.set_state(BeautyAnalysis.free_chat)
    await callback.answer()

@dp.callback_query(F.data == "how_it_works")
async def how_it_works(callback: CallbackQuery):
    text = (
        "❓ <b>Как работает BELLEZA AI</b>\n\n"
        "1️⃣ Нажимаешь «Начать анализ»\n"
        "2️⃣ Выбираешь пол и возраст\n"
        "3️⃣ Загружаешь фото\n"
        "4️⃣ Получаешь БЕСПЛАТНЫЙ базовый анализ\n\n"
        "💎 <b>Premium (платно):</b>\n"
        "• Face Premium (299 сом) - корейский тип лица (животный), цветотип, архетипы (Драматик/Натурал/Гамин/Романтик/Классик), макияж с оттенками продуктов, стиль\n"
        "• Skin Premium (299 сом) - анализ кожи с подбором ухода (кислоты, продукты)\n"
        "• Full Premium (499 сом) - всё вместе\n\n"
        "Оплата по QR-коду, после оплаты отправляешь чек на проверку\n\n"
        "⚠️ Все рекомендации AI, не заменяют консультацию специалиста"
    )
    await callback.message.edit_text(text, reply_markup=get_back_to_main_keyboard(), parse_mode="HTML")
    await callback.answer()

@dp.callback_query(F.data == "show_payment")
async def show_payment(callback: CallbackQuery):
    await show_payment_info(callback.message)

async def show_payment_info(message: Message):
    user_id = message.from_user.id
    if is_user_paid(user_id):
        text = "✅ <b>У тебя уже есть Premium!</b>"
        builder = get_back_to_main_keyboard()
    else:
        text = (
            "💎 <b>Premium — выбери тип:</b>\n\n"
            "💄 Face Premium (299 сом) - анализ лица\n"
            "🧴 Skin Premium (299 сом) - уход за кожей\n"
            "👑 Full Premium (499 сом) - всё вместе\n\n"
            "👇 <b>Нажми «Выбрать Premium» для продолжения</b>"
        )
        builder = get_payment_keyboard()
    
    await message.answer(text, reply_markup=builder, parse_mode="HTML")

@dp.callback_query(F.data == "choose_premium")
async def choose_premium(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "💎 <b>Выбери тип Premium:</b>\n\n"
        "💄 <b>Face Premium (299 сом)</b> - анализ лица:\n"
        "• Корейский тип (лиса/кошка/собака/зайка/олень/медведь)\n"
        "• Цветотип (зима/весна/лето/осень)\n"
        "• Архетипы (Драматик/Натурал/Гамин/Романтик/Классик)\n"
        "• Макияж и оттенки продуктов\n"
        "• Стиль\n\n"
        "🧴 <b>Skin Premium (299 сом)</b> - уход за кожей:\n"
        "• Тип кожи и проблемы\n"
        "• Рекомендации по кислотам\n"
        "• Индивидуальный уход (утро/вечер/неделя)\n"
        "• Конкретные продукты\n\n"
        "👑 <b>Full Premium (499 сом)</b> - всё вместе\n\n"
        "⚠️ Нажимая «Оплатить», ты соглашаешься, что рекомендации AI и админ не несут ответственности",
        parse_mode="HTML",
        reply_markup=get_premium_type_keyboard()
    )
    await state.set_state(BeautyAnalysis.choosing_premium_type)
    await callback.answer()

@dp.callback_query(F.data.startswith("premium_"))
async def premium_selected(callback: CallbackQuery, state: FSMContext):
    premium_type = callback.data.replace("premium_", "")
    
    await state.update_data(selected_premium=premium_type)
    
    await callback.message.edit_text(
        f"✅ Выбран Premium: {premium_type}\n\n"
        f"💰 Сумма к оплате: {'499' if premium_type == 'full' else '299'} сом\n\n"
        f"Нажми «Получить QR-код» для оплаты.",
        parse_mode="HTML"
    )
    
    await get_qr(callback)
    await callback.answer()

@dp.callback_query(F.data == "send_receipt")
async def send_receipt(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer(
        "📸 <b>Отправь скриншот или фото чека об оплате</b>",
        parse_mode="HTML"
    )
    await state.set_state(BeautyAnalysis.waiting_for_receipt)
    await callback.answer()

@dp.callback_query(F.data.startswith("approve_"))
async def approve_payment(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Только админ может подтверждать оплату!", show_alert=True)
        return
    
    try:
        parts = callback.data.split("_")
        user_id = int(parts[1])
        premium_type = parts[2] if len(parts) > 2 else "face"
        
        user_data = get_user_data(user_id)
        user_data["paid"] = True
        user_data["premium_type"] = premium_type
        logger.info(f"✅ Premium {premium_type} активирован для пользователя {user_id}")
        
        pending_analysis = user_data.get("pending_analysis")
        
        try:
            if pending_analysis and premium_type in ["face", "full"]:
                analysis = pending_analysis
                
                gender_text = "девушка" if analysis.get("gender") == "female" else "парень" if analysis.get("gender") == "male" else "человек"
                age_group = analysis.get("age_group", "не указан")
                
                full_text = (
                    f"✅ <b>Оплата подтверждена! Вот твой полный анализ:</b>\n\n"
                    f"🔬 <b>Анализ для {gender_text} {age_group}</b>\n\n"
                    f"🧬 <b>Форма лица:</b> {analysis['face_analysis']['shape']}\n"
                    f"🦊 <b>Корейский тип:</b> {analysis['face_analysis'].get('korean_animal_type', 'не определен')}\n\n"
                    f"✨ <b>Ключевые черты:</b>\n"
                )
                for feature in analysis['face_analysis']['key_features']:
                    full_text += f"• {feature}\n"
                
                full_text += f"\n⚡️ <b>Энергетика:</b> {analysis['face_analysis']['vibe']}\n"
                full_text += f"🎨 <b>Цветотип:</b> {analysis.get('color_type', 'не определен')}\n"
                full_text += "\n—\n\n"
                full_text += f"🎭 <b>АРХЕТИП: {analysis['archetypes']['main']['name']}</b>\n"
                full_text += f"📝 {analysis['archetypes']['main']['desc']}\n"
                full_text += f"⚡️ Энергия: {analysis['archetypes']['main']['energy']}\n\n"
                
                full_text += "💄 <b>МАКИЯЖ</b>\n"
                full_text += f"🎯 Акцент на: {', '.join(analysis['makeup']['accent_zones'])}\n"
                full_text += f"🔧 Техники: {', '.join(analysis['makeup']['recommended_techniques'])}\n"
                full_text += f"🎨 Твои оттенки: {', '.join(analysis['makeup']['colors'])}\n"
                full_text += f"🛍 Оттенки продуктов: {', '.join(analysis['makeup'].get('product_shades', ['индивидуальный подбор']))}\n\n"
                
                full_text += "👗 <b>СТИЛЬ</b>\n"
                full_text += f"{analysis['style'].get('style_description', '')}\n"
                full_text += "Примеры образов:\n"
                for ex in analysis['style']['clothes_examples']:
                    full_text += f"• {ex}\n"
                
                full_text += "\n📱 <b>СОЦСЕТИ</b>\n"
                full_text += f"Твоя эстетика: {analysis['social_media']['esthetic']}\n"
                full_text += f"{analysis['social_media']['esthetic_desc']}\n"
                
                await bot.send_message(user_id, full_text, parse_mode="HTML")
                user_data["pending_analysis"] = None
            
            if premium_type in ["skin", "full"] and user_data.get("skin_analysis"):
                skin = user_data["skin_analysis"]
                skin_text = (
                    f"🧴 <b>АНАЛИЗ КОЖИ И УХОД</b>\n\n"
                    f"🧪 <b>Тип кожи:</b> {skin.get('skin_type', 'не определен')}\n"
                    f"⚠️ <b>Проблемы:</b> {', '.join(skin.get('concerns', ['не указаны']))}\n\n"
                    
                    f"🌅 <b>УТРЕННИЙ УХОД:</b>\n"
                )
                for step in skin.get('routine', {}).get('morning', []):
                    skin_text += f"• {step}\n"
                
                skin_text += f"\n🌙 <b>ВЕЧЕРНИЙ УХОД:</b>\n"
                for step in skin.get('routine', {}).get('evening', []):
                    skin_text += f"• {step}\n"
                
                skin_text += f"\n🧪 <b>КИСЛОТЫ:</b>\n"
                skin_text += f"Рекомендуемые: {', '.join(skin.get('acids', {}).get('recommended', []))}\n"
                skin_text += f"Как использовать: {skin.get('acids', {}).get('how_to_use', '')}\n"
                skin_text += f"Осторожно: {skin.get('acids', {}).get('caution', '')}\n\n"
                
                skin_text += f"🛒 <b>РЕКОМЕНДУЕМЫЕ ПРОДУКТЫ:</b>\n"
                skin_text += f"• Очищение: {skin.get('products', {}).get('cleanser', '')}\n"
                skin_text += f"• Тонер: {skin.get('products', {}).get('toner', '')}\n"
                skin_text += f"• Сыворотка: {skin.get('products', {}).get('serum', '')}\n"
                skin_text += f"• Крем: {skin.get('products', {}).get('moisturizer', '')}\n"
                skin_text += f"• SPF: {skin.get('products', {}).get('sunscreen', '')}\n\n"
                
                skin_text += f"⚠️ {skin.get('disclaimer', 'Рекомендации AI')}"
                
                await bot.send_message(user_id, skin_text, parse_mode="HTML")
                user_data["skin_analysis"] = None
            
            if not pending_analysis and not user_data.get("skin_analysis"):
                await bot.send_message(
                    user_id,
                    f"✅ <b>Оплата подтверждена!</b>\n\n"
                    f"Premium {premium_type} активирован.\n"
                    f"{'Загрузи фото для анализа лица.' if premium_type in ['face', 'full'] else ''} "
                    f"{'Пройди опрос для анализа кожи.' if premium_type in ['skin', 'full'] else ''}",
                    parse_mode="HTML"
                )
                
            logger.info(f"✅ Уведомление отправлено пользователю {user_id}")
            
        except Exception as e:
            logger.error(f"❌ Ошибка при отправке уведомления пользователю {user_id}: {e}")
        
        await callback.message.edit_caption(
            caption=f"✅ Оплата {premium_type} подтверждена. Уведомление отправлено."
        )
        await callback.answer("Оплата подтверждена!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка в approve_payment: {e}")
        await callback.answer("Произошла ошибка при подтверждении", show_alert=True)

@dp.callback_query(F.data.startswith("reject_"))
async def reject_payment(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Только админ может отклонять чеки!", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[1])
    
    await bot.send_message(
        user_id,
        "❌ <b>Чек не прошел проверку</b>\n\n"
        "Возможно, проблема с оплатой или скриншотом.\n"
        "Попробуй еще раз или свяжись с @gnida",
        parse_mode="HTML"
    )
    
    await callback.message.edit_caption(
        caption="❌ Чек отклонен. Пользователю отправлено уведомление."
    )
    await callback.answer("Чек отклонен")

@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    
    await callback.message.answer(
        "🔙 Возврат в главное меню",
        reply_markup=types.ReplyKeyboardRemove()
    )
    
    await cmd_start(callback.message)
    await callback.answer()

@dp.callback_query(F.data == "get_qr")
async def get_qr(callback: CallbackQuery):
    try:
        if os.path.exists(QR_CODE_PATH):
            photo = FSInputFile(QR_CODE_PATH)
            await callback.message.answer_photo(
                photo=photo,
                caption="📱 <b>QR-код для оплаты</b>\n\n"
                        "1. Отсканируй код\n"
                        "2. Оплати нужную сумму\n"
                        "3. Нажми «Я оплатил(а)» и отправь скриншот/чек",
                parse_mode="HTML"
            )
        else:
            await callback.message.answer("❌ QR-код временно недоступен")
    except Exception as e:
        logger.error(f"QR error: {e}")
        await callback.message.answer("❌ Ошибка при загрузке QR-кода")
    
    await callback.answer()

@dp.message(BeautyAnalysis.waiting_for_gender)
async def handle_gender(message: Message, state: FSMContext):
    gender_map = {
        "👩 Женский": "female",
        "👨 Мужской": "male",
        "⚡ Не указывать": "unspecified"
    }
    
    selected_gender = gender_map.get(message.text)
    
    if selected_gender:
        await state.update_data(gender=selected_gender)
        
        user_data = get_user_data(message.from_user.id)
        user_data["gender"] = selected_gender
        
        await message.answer(
            "📅 <b>Шаг 2 из 3: Твой возраст?</b>",
            parse_mode="HTML",
            reply_markup=get_age_keyboard()
        )
        await state.set_state(BeautyAnalysis.waiting_for_age)
    else:
        await message.answer(
            "Пожалуйста, выбери пол из предложенных вариантов:",
            reply_markup=get_gender_keyboard()
        )

@dp.message(BeautyAnalysis.waiting_for_age)
async def handle_age(message: Message, state: FSMContext):
    age_text = message.text.replace("📱 ", "").replace("🌟 ", "").replace("✨ ", "").replace("👑 ", "")
    
    valid_ages = ["до 17 лет", "17-35 лет", "36-60 лет", "60+ лет"]
    
    if age_text in valid_ages:
        await state.update_data(age_group=age_text)
        
        user_data = get_user_data(message.from_user.id)
        user_data["age_group"] = age_text
        
        await message.answer(
            "📸 <b>Шаг 3 из 3: Отправь фото</b>\n\n"
            "📌 Желательно без макияжа\n"
            "📌 При хорошем освещении\n"
            "📌 Лицо должно быть хорошо видно",
            parse_mode="HTML",
            reply_markup=types.ReplyKeyboardRemove()
        )
        await state.set_state(BeautyAnalysis.waiting_for_photo)
    else:
        await message.answer(
            "Пожалуйста, выбери возраст из вариантов:",
            reply_markup=get_age_keyboard()
        )

@dp.message(BeautyAnalysis.free_chat)
async def handle_free_chat(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    user_data["user_id"] = message.from_user.id
    
    await bot.send_chat_action(message.chat.id, action="typing")
    
    response = await gemini_chat_response(message.text, user_data)
    
    await message.answer(response, parse_mode="HTML")

@dp.message(BeautyAnalysis.waiting_for_receipt, F.photo)
async def handle_receipt(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user_data_state = await state.get_data()
    premium_type = user_data_state.get("selected_premium", "face")
    
    photo = message.photo[-1]
    file_id = photo.file_id
    
    # Сохраняем чек
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"receipt_{user_id}_{premium_type}_{timestamp}.jpg"
    filepath = os.path.join(RECEIPTS_DIR, filename)
    
    try:
        file = await bot.get_file(file_id)
        await bot.download_file(file.file_path, destination=filepath)
        logger.info(f"✅ Чек сохранен: {filepath}")
    except Exception as e:
        logger.error(f"Ошибка при сохранении чека: {e}")
    
    user_info = (
        f"👤 <b>Новый чек на проверку</b>\n\n"
        f"ID: {user_id}\n"
        f"Premium: {premium_type}\n"
        f"Username: @{message.from_user.username or 'нет'}\n"
        f"Имя: {message.from_user.full_name}\n"
        f"Файл: {filename}\n"
    )
    
    user_data = get_user_data(user_id)
    if user_data.get("gender"):
        gender_text = "👩 Женский" if user_data["gender"] == "female" else "👨 Мужской" if user_data["gender"] == "male" else "⚡ Не указан"
        user_info += f"Пол: {gender_text}\n"
    if user_data.get("age_group"):
        user_info += f"Возраст: {user_data['age_group']}\n"
    
    await bot.send_photo(
        ADMIN_ID,
        photo.file_id,
        caption=user_info,
        parse_mode="HTML",
        reply_markup=get_admin_approve_keyboard(user_id, premium_type)
    )
    
    await message.answer(
        "✅ <b>Чек отправлен на проверку!</b>\n\n"
        "Администратор проверит оплату в ближайшее время.\n"
        "Как только оплата подтвердится, ты получишь доступ к Premium.",
        parse_mode="HTML"
    )
    await state.clear()

@dp.message(BeautyAnalysis.waiting_for_photo, F.photo)
async def handle_photo(message: Message, state: FSMContext):
    user_id = message.from_user.id
    user_data_state = await state.get_data()
    
    gender = user_data_state.get('gender', 'unspecified')
    age_group = user_data_state.get('age_group', 'не указан')
    
    db_user = get_user_data(user_id)
    db_user["gender"] = gender
    db_user["age_group"] = age_group
    
    await state.set_state(BeautyAnalysis.processing_photo)
    
    photo = message.photo[-1]
    file_id = photo.file_id
    file_unique_id = photo.file_unique_id
    
    # СОХРАНЯЕМ ФОТО
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{user_id}_{timestamp}.jpg"
    filepath = os.path.join(PHOTOS_DIR, filename)
    
    try:
        file = await bot.get_file(file_id)
        await bot.download_file(file.file_path, destination=filepath)
        logger.info(f"✅ Фото сохранено: {filepath}")
        
        if filepath not in db_user.get("photos", []):
            db_user.setdefault("photos", []).append(filepath)
            if len(db_user["photos"]) > 10:
                db_user["photos"] = db_user["photos"][-10:]
    except Exception as e:
        logger.error(f"Ошибка при сохранении фото: {e}")
        filepath = None
    
    cached = get_cached_analysis(user_id, file_unique_id)
    
    processing_msg = await message.answer(
        "🔄 <b>BELLEZA AI анализирует твою внешность...</b>",
        parse_mode="HTML"
    )
    
    if cached and not cached.get("is_fallback"):
        analysis = cached
        await processing_msg.edit_text("✅ Анализ найден в истории!")
    else:
        file = await bot.get_file(file_id)
        file_path = file.file_path
        photo_bytes = await bot.download_file(file_path)
        
        analysis = await gemini_analyze_face(photo_bytes.read(), gender, age_group)
        save_analysis(user_id, analysis, file_unique_id, filepath)
    
    user_paid = is_user_paid(user_id)
    premium_type = db_user.get("premium_type", "face")
    
    gender_text = "девушка" if gender == "female" else "парень" if gender == "male" else "человек"
    
    base_text = (
        f"🔬 <b>Базовый анализ для {gender_text} {age_group}</b>\n\n"
        f"🧬 <b>Форма лица:</b> {analysis['face_analysis']['shape']}\n\n"
        f"✨ <b>Ключевые черты:</b>\n"
    )
    for feature in analysis['face_analysis']['key_features']:
        base_text += f"• {feature}\n"
    
    base_text += f"\n⚡️ <b>Энергетика:</b> {analysis['face_analysis']['vibe']}\n"
    
    if user_paid and premium_type in ["face", "full"]:
        full_text = base_text + "\n"
        full_text += "—\n\n"
        full_text += f"🦊 <b>КОРЕЙСКИЙ ТИП:</b> {analysis['face_analysis'].get('korean_animal_type', 'не определен')}\n"
        full_text += f"🎨 <b>ЦВЕТОТИП:</b> {analysis.get('color_type', 'не определен')}\n\n"
        full_text += f"🎭 <b>АРХЕТИП: {analysis['archetypes']['main']['name']}</b>\n"
        full_text += f"📝 {analysis['archetypes']['main']['desc']}\n"
        full_text += f"⚡️ Энергия: {analysis['archetypes']['main']['energy']}\n\n"
        
        full_text += "💄 <b>МАКИЯЖ</b>\n"
        full_text += f"🎯 Акцент на: {', '.join(analysis['makeup']['accent_zones'])}\n"
        full_text += f"🔧 Техники: {', '.join(analysis['makeup']['recommended_techniques'])}\n"
        full_text += f"🎨 Твои оттенки: {', '.join(analysis['makeup']['colors'])}\n"
        full_text += f"🛍 Оттенки продуктов: {', '.join(analysis['makeup'].get('product_shades', ['индивидуальный подбор']))}\n\n"
        
        full_text += "👗 <b>СТИЛЬ</b>\n"
        full_text += f"{analysis['style'].get('style_description', '')}\n"
        full_text += "Примеры образов:\n"
        for ex in analysis['style']['clothes_examples']:
            full_text += f"• {ex}\n"
        
        await processing_msg.edit_text(full_text, parse_mode="HTML")
    else:
        db_user["pending_analysis"] = analysis
        
        base_text += "\n—\n"
        base_text += "✨ <b>Хочешь получить ПОЛНЫЙ анализ?</b>\n\n"
        base_text += "В Premium ты узнаешь:\n"
        base_text += "• 🦊 Корейский тип лица (лиса/кошка/собака/зайка/олень/медведь)\n"
        base_text += "• 🎨 Цветотип\n"
        base_text += "• 🎭 Архетип (Драматик/Натурал/Гамин/Романтик/Классик)\n"
        base_text += "• 💄 Макияж и оттенки продуктов\n"
        base_text += "• 👗 Стиль\n\n"
        base_text += "💰 Всего 299 сом за Face Premium!\n\n"
        base_text += "Нажми «Premium» в меню для оплаты."
        
        await processing_msg.edit_text(base_text, parse_mode="HTML")
    
    await message.answer(
        "👇 Что делаем дальше?",
        reply_markup=get_after_analysis_keyboard(user_paid)
    )
    await state.clear()

@dp.message(BeautyAnalysis.waiting_for_photo)
async def handle_wrong_input(message: Message):
    await message.answer("❌ Пожалуйста, отправьте фотографию в формате изображения.")

@dp.message(BeautyAnalysis.waiting_for_receipt)
async def handle_wrong_receipt(message: Message):
    await message.answer("❌ Пожалуйста, отправь скриншот или фото чека.")

@dp.message()
async def handle_any_message(message: Message):
    user_data = get_user_data(message.from_user.id)
    user_data["user_id"] = message.from_user.id
    
    await bot.send_chat_action(message.chat.id, action="typing")
    
    response = await gemini_chat_response(message.text, user_data)
    
    if len(response) > 4000:
        parts = [response[i:i+4000] for i in range(0, len(response), 4000)]
        for part in parts:
            await message.answer(part, parse_mode="HTML")
    else:
        await message.answer(response, parse_mode="HTML")

async def main():
    logger.info("=" * 60)
    logger.info("🚀 Запуск BELLEZA AI (Полная версия)")
    logger.info(f"🤖 Bot token: {BOT_TOKEN[:10]}...")
    logger.info(f"🔑 Gemini API: {GEMINI_API_KEY[:10]}...")
    logger.info(f"👤 Admin ID: {ADMIN_ID}")
    logger.info(f"📁 Фото сохраняются в: {PHOTOS_DIR}")
    logger.info(f"📁 Чеки сохраняются в: {RECEIPTS_DIR}")
    logger.info("=" * 60)
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())