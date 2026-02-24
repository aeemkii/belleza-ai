
# import asyncio
# import logging
# import json
# import re
# import os
# import hashlib
# import io
# from datetime import datetime
# from pathlib import Path
# from typing import Dict, Any, Optional

# from aiogram import Bot, Dispatcher, types, F
# from aiogram.filters import Command
# from aiogram.fsm.context import FSMContext
# from aiogram.fsm.state import StatesGroup, State
# from aiogram.fsm.storage.memory import MemoryStorage
# from aiogram.types import Message, CallbackQuery, FSInputFile
# from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

# import google.generativeai as genai
# from PIL import Image
# from dotenv import load_dotenv

# # ==================== ЗАГРУЗКА КОНФИГУРАЦИИ ====================
# load_dotenv()

# # Твои токены
# BOT_TOKEN = "8609805324:AAHmaHJfblr4k94yeDITSNWVIwrtAhA1gC4"
# GEMINI_API_KEY = "AIzaSyBVY5ZUWe2GtE2D_x2Jstbo7Z65epCMDEk"
# ADMIN_ID = 6872530752  


# # Проверка наличия токенов
# if not BOT_TOKEN:
#     raise ValueError("BOT_TOKEN не найден")
# if not GEMINI_API_KEY:
#     raise ValueError("GEMINI_API_KEY не найден")
# if not ADMIN_ID:
#     raise ValueError("ADMIN_ID не найден (укажи свой Telegram ID)")

# # Настройка Gemini - используем актуальные модели
# genai.configure(api_key=GEMINI_API_KEY)

# # Настройки логирования
# logging.basicConfig(
#     level=logging.INFO,
#     format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
# )
# logger = logging.getLogger(__name__)

# # ==================== ИНИЦИАЛИЗАЦИЯ БОТА ====================
# bot = Bot(token=BOT_TOKEN)
# dp = Dispatcher(storage=MemoryStorage())

# # ID админа для проверки чеков
# ADMIN_CHAT_ID = ADMIN_ID

# # Путь к QR-коду для оплаты
# QR_CODE_PATH = "qr_code.jpg"  # Положи файл с QR-кодом в папку с ботом

# # ==================== СОЗДАЕМ ПАПКУ ДЛЯ ФОТО ====================
# PHOTOS_DIR = "user_photos"
# if not os.path.exists(PHOTOS_DIR):
#     os.makedirs(PHOTOS_DIR)
#     logger.info(f"✅ Создана папка для фото: {PHOTOS_DIR}")

# # ==================== БАЗА ДАННЫХ ПОЛЬЗОВАТЕЛЕЙ ====================
# users_db: Dict[int, Dict[str, Any]] = {}
# pending_payments: Dict[int, Dict[str, Any]] = {}

# def get_user_data(user_id: int) -> Dict[str, Any]:
#     """Получить или создать данные пользователя"""
#     if user_id not in users_db:
#         users_db[user_id] = {
#             "paid": False,
#             "gender": None,
#             "age_group": None,
#             "analysis_history": [],
#             "chat_history": [],
#             "pending_analysis": None,
#             "photos": []  # Список сохраненных фото
#         }
#     return users_db[user_id]

# def is_user_paid(user_id: int) -> bool:
#     return get_user_data(user_id)["paid"]

# def mark_user_paid(user_id: int):
#     users_db[user_id]["paid"] = True
#     # Если есть сохраненный анализ, возвращаем его
#     if users_db[user_id].get("pending_analysis"):
#         return users_db[user_id]["pending_analysis"]
#     return None

# def save_analysis(user_id: int, analysis: dict, photo_hash: str, photo_path: str = None):
#     """Сохранить анализ в историю с указанием пути к фото"""
#     users_db[user_id]["analysis_history"].append({
#         "photo_hash": photo_hash,
#         "photo_path": photo_path,
#         "analysis": analysis,
#         "date": datetime.now().isoformat()
#     })
#     # Оставляем только последние 5 анализов
#     if len(users_db[user_id]["analysis_history"]) > 5:
#         users_db[user_id]["analysis_history"] = users_db[user_id]["analysis_history"][-5:]

# def get_cached_analysis(user_id: int, photo_hash: str) -> Optional[dict]:
#     """Получить кэшированный анализ для конкретного фото"""
#     user_data = get_user_data(user_id)
#     for item in user_data["analysis_history"]:
#         if item["photo_hash"] == photo_hash:
#             return item["analysis"]
#     return None

# def add_to_chat_history(user_id: int, role: str, message: str):
#     """Добавить сообщение в историю чата"""
#     user_data = get_user_data(user_id)
#     user_data["chat_history"].append({
#         "role": role,
#         "message": message,
#         "date": datetime.now().isoformat()
#     })
#     # Оставляем только последние 10 сообщений
#     if len(user_data["chat_history"]) > 10:
#         user_data["chat_history"] = user_data["chat_history"][-5:]

# # ==================== СОСТОЯНИЯ FSM ====================
# class BeautyAnalysis(StatesGroup):
#     waiting_for_gender = State()      # Ожидание выбора пола
#     waiting_for_age = State()          # Ожидание выбора возраста
#     waiting_for_photo = State()        # Ожидание фото
#     processing_photo = State()         # Обработка фото
#     free_chat = State()                # Свободный чат
#     waiting_for_receipt = State()      # Ожидание чека после оплаты

# # ==================== ФУНКЦИИ ДЛЯ РАБОТЫ С GEMINI ====================

# async def gemini_analyze_face(photo_bytes: bytes, gender: str, age_group: str) -> dict:
#     """
#     Реальный анализ фото через Gemini 1.5 Flash (стабильная версия)
#     """
#     try:
#         # Используем стабильную модель Gemini 1.5 Flash
#         model = genai.GenerativeModel('gemini-1.5-flash')
        
#         # Открываем изображение
#         image = Image.open(io.BytesIO(photo_bytes))
        
#         # Промпт для анализа
#         prompt = f"""Ты — профессиональный имидж-аналитик, стилист и эксперт по внешности.
        
# Проанализируй фото человека (пол: {gender}, возрастная группа: {age_group}) и верни ТОЛЬКО JSON.

# Формат ответа (строго JSON, без пояснений):
# {{
#     "face_analysis": {{
#         "shape": "форма лица (овал/круг/квадрат/сердце/прямоугольник)",
#         "key_features": ["черта1", "черта2", "черта3", "черта4"],
#         "vibe": "основная энергетика",
#         "associations": ["ассоциация1", "ассоциация2", "ассоциация3"]
#     }},
#     "archetypes": {{
#         "main": {{
#             "name": "главный архетип",
#             "desc": "описание",
#             "energy": "энергия архетипа"
#         }}
#     }},
#     "makeup": {{
#         "accent_zones": ["зона1", "зона2"],
#         "recommended_techniques": ["техника1", "техника2", "техника3"],
#         "colors": ["цвет1", "цвет2", "цвет3", "цвет4"],
#         "season": "цветотип (зима/весна/лето/осень)"
#     }},
#     "style": {{
#         "clothes_examples": ["образ1", "образ2", "образ3"]
#     }},
#     "social_media": {{
#         "esthetic": "название эстетики",
#         "esthetic_desc": "описание",
#         "reels_tips": ["совет1", "совет2", "совет3"]
#     }}
# }}

# Анализируй РЕАЛЬНЫЕ черты лица на фото. Будь конкретным и точным."""
        
#         # Отправляем запрос
#         response = model.generate_content([prompt, image])
        
#         # Парсим JSON из ответа
#         json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
#         if json_match:
#             analysis = json.loads(json_match.group())
#             analysis["gender"] = gender
#             analysis["age_group"] = age_group
#             analysis["analysis_date"] = datetime.now().isoformat()
#             return analysis
#         else:
#             logger.error(f"Не удалось найти JSON в ответе: {response.text[:200]}")
#             raise ValueError("No JSON in response")
            
#     except Exception as e:
#         logger.error(f"Ошибка при анализе фото: {e}")
#         return generate_fallback_analysis(gender, age_group)
#     """
#     Реальный анализ фото через Gemini 2.0 Flash
#     """
#     try:
#         # Используем актуальную модель Gemini 2.0 Flash
#         model = genai.GenerativeModel('gemini-2.0-flash-exp')
        
#         # Открываем изображение
#         image = Image.open(io.BytesIO(photo_bytes))
        
#         # Промпт для анализа
#         prompt = f"""Ты — профессиональный имидж-аналитик, стилист и эксперт по внешности.
        
# Проанализируй фото человека (пол: {gender}, возрастная группа: {age_group}) и верни ТОЛЬКО JSON.

# Формат ответа (строго JSON, без пояснений):
# {{
#     "face_analysis": {{
#         "shape": "форма лица (овал/круг/квадрат/сердце/прямоугольник)",
#         "key_features": ["черта1", "черта2", "черта3", "черта4"],
#         "vibe": "основная энергетика",
#         "associations": ["ассоциация1", "ассоциация2", "ассоциация3"]
#     }},
#     "archetypes": {{
#         "main": {{
#             "name": "главный архетип",
#             "desc": "описание",
#             "energy": "энергия архетипа"
#         }}
#     }},
#     "makeup": {{
#         "accent_zones": ["зона1", "зона2"],
#         "recommended_techniques": ["техника1", "техника2", "техника3"],
#         "colors": ["цвет1", "цвет2", "цвет3", "цвет4"],
#         "season": "цветотип (зима/весна/лето/осень)"
#     }},
#     "style": {{
#         "clothes_examples": ["образ1", "образ2", "образ3"]
#     }},
#     "social_media": {{
#         "esthetic": "название эстетики",
#         "esthetic_desc": "описание",
#         "reels_tips": ["совет1", "совет2", "совет3"]
#     }}
# }}

# Анализируй РЕАЛЬНЫЕ черты лица на фото. Будь конкретным и точным."""
        
#         # Отправляем запрос
#         response = model.generate_content([prompt, image])
        
#         # Парсим JSON из ответа
#         json_match = re.search(r'\{.*\}', response.text, re.DOTALL)
#         if json_match:
#             analysis = json.loads(json_match.group())
#             analysis["gender"] = gender
#             analysis["age_group"] = age_group
#             analysis["analysis_date"] = datetime.now().isoformat()
#             return analysis
#         else:
#             logger.error(f"Не удалось найти JSON в ответе: {response.text[:200]}")
#             raise ValueError("No JSON in response")
            
#     except Exception as e:
#         logger.error(f"Ошибка при анализе фото: {e}")
#         return generate_fallback_analysis(gender, age_group)

# async def gemini_chat_response(user_message: str, user_data: dict) -> str:
#     """
#     Ответ в чате через Gemini 1.5 Flash (стабильная версия)
#     """
#     try:
#         # Используем стабильную модель Gemini 1.5 Flash
#         model = genai.GenerativeModel('gemini-1.5-flash')
        
#         # Формируем контекст пользователя
#         gender_text = {
#             "female": "девушка",
#             "male": "парень",
#             "unspecified": "человек"
#         }.get(user_data.get("gender"), "человек")
        
#         age_text = f", возраст {user_data.get('age_group', 'не указан')}" if user_data.get("age_group") else ""
        
#         # Добавляем историю чата для контекста
#         history_text = ""
#         if user_data.get("chat_history"):
#             last_messages = user_data["chat_history"][-5:]
#             history = "\n".join([
#                 f"{msg['role']}: {msg['message']}" 
#                 for msg in last_messages
#             ])
#             history_text = f"\n\nИстория диалога:\n{history}"
        
#         system_prompt = f"""Ты — BELLEZA AI, персональный AI-стилист. 
        
# Ты общаешься с {gender_text}{age_text}.

# Твоя задача: помогать с вопросами о красоте, стиле, макияже, уходе, соцсетях.
# Отвечай как профессиональный стилист: конкретно, структурированно, с примерами.
# Будь дружелюбным, но эксперным. Используй эмодзи для наглядности.

# Premium стоит 299₽ разово, оплата по QR-коду с ручной проверкой чека.

# Информация о пользователе: {gender_text}{age_text}{history_text}
# """
        
#         # Отправляем запрос
#         response = model.generate_content(system_prompt + "\n\nВопрос пользователя: " + user_message)
        
#         # Сохраняем в историю
#         add_to_chat_history(user_data.get("user_id", 0), "user", user_message)
#         add_to_chat_history(user_data.get("user_id", 0), "assistant", response.text)
        
#         return response.text
        
#     except Exception as e:
#         logger.error(f"Gemini chat error: {e}")
#         error_message = str(e)
#         if "404" in error_message:
#             return "🔧 Ведутся технические работы с AI. Пожалуйста, попробуй через несколько минут."
#         else:
#             return "✨ Извини, сейчас небольшие технические сложности. Попробуй переформулировать вопрос или задать чуть позже."
# def generate_fallback_analysis(gender: str, age_group: str) -> dict:
#     """Заглушка на случай ошибки API"""
#     logger.warning(f"Используется fallback анализ для {gender}, {age_group}")
    
#     base = {
#         "female": {
#             "face_analysis": {
#                 "shape": "овальное",
#                 "key_features": ["выразительные глаза", "гармоничные черты", "аккуратные брови", "плавные линии"],
#                 "vibe": "мягкая уверенность",
#                 "associations": ["утренний свет", "спокойное море", "цветущий сад"]
#             },
#             "archetypes": {
#                 "main": {
#                     "name": "Гармоничная",
#                     "desc": "Твоя внешность сбалансирована и приятна, вызывает доверие",
#                     "energy": "спокойствие и уверенность"
#                 }
#             },
#             "makeup": {
#                 "accent_zones": ["глаза", "скулы"],
#                 "recommended_techniques": ["натуральный макияж", "легкое сияние", "аккуратные стрелки"],
#                 "colors": ["бежевый", "персиковый", "розовый", "коричневый"],
#                 "season": "лето"
#             },
#             "style": {
#                 "clothes_examples": ["классический стиль", "минимализм", "романтичные блузы + джинсы"]
#             },
#             "social_media": {
#                 "esthetic": "Clean Girl",
#                 "esthetic_desc": "естественная эстетика, чистота, здоровая кожа",
#                 "reels_tips": ["снимай при дневном свете", "крупные планы лица", "замедленные движения"]
#             }
#         },
#         "male": {
#             "face_analysis": {
#                 "shape": "овальное",
#                 "key_features": ["четкие скулы", "выразительный взгляд", "волевой подбородок", "прямой нос"],
#                 "vibe": "уверенная сдержанность",
#                 "associations": ["горный воздух", "крепкий кофе", "кожаное кресло"]
#             },
#             "archetypes": {
#                 "main": {
#                     "name": "Уверенный",
#                     "desc": "Твоя внешность транслирует спокойную уверенность и надежность",
#                     "energy": "стабильность и сила"
#                 }
#             },
#             "makeup": {
#                 "accent_zones": ["брови", "кожа"],
#                 "recommended_techniques": ["уход за кожей", "коррекция бровей", "естественный вид"],
#                 "colors": ["натуральные", "серые", "синие"],
#                 "season": "зима"
#             },
#             "style": {
#                 "clothes_examples": ["классический костюм", "кэжуал с пиджаком", "качественный трикотаж"]
#             },
#             "social_media": {
#                 "esthetic": "Premium Casual",
#                 "esthetic_desc": "сдержанная роскошь, качественные вещи",
#                 "reels_tips": ["естественное освещение", "смена планов", "минималистичный фон"]
#             }
#         }
#     }
    
#     result = base.get(gender, base["female"]).copy()
#     result["gender"] = gender
#     result["age_group"] = age_group
#     result["analysis_date"] = datetime.now().isoformat()
#     result["is_fallback"] = True
#     return result

# # ==================== КЛАВИАТУРЫ ====================

# def get_gender_keyboard():
#     """Клавиатура для выбора пола"""
#     builder = ReplyKeyboardBuilder()
#     builder.add(types.KeyboardButton(text="👩 Женский"))
#     builder.add(types.KeyboardButton(text="👨 Мужской"))
#     builder.add(types.KeyboardButton(text="⚡ Не указывать"))
#     builder.adjust(2, 1)
#     return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

# def get_age_keyboard():
#     """Клавиатура для выбора возрастной группы"""
#     builder = ReplyKeyboardBuilder()
#     builder.add(types.KeyboardButton(text="📱 до 17 лет"))
#     builder.add(types.KeyboardButton(text="🌟 17-35 лет"))
#     builder.add(types.KeyboardButton(text="✨ 36-60 лет"))
#     builder.add(types.KeyboardButton(text="👑 60+ лет"))
#     builder.adjust(2, 2)
#     return builder.as_markup(resize_keyboard=True, one_time_keyboard=True)

# def get_start_keyboard():
#     """Главное меню"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="🔍 Начать анализ внешности",
#         callback_data="start_analysis"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="💎 Premium 299₽",
#         callback_data="show_payment"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="❓ Как это работает",
#         callback_data="how_it_works"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="💬 Задать вопрос",
#         callback_data="ask_question"
#     ))
#     builder.adjust(1)
#     return builder.as_markup()

# def get_payment_keyboard():
#     """Клавиатура для оплаты"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="💳 Получить QR-код для оплаты",
#         callback_data="get_qr"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="✅ Я оплатил(а), отправить чек",
#         callback_data="send_receipt"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="◀ На главную",
#         callback_data="back_to_main"
#     ))
#     builder.adjust(1)
#     return builder.as_markup()

# def get_back_to_main_keyboard():
#     """Клавиатура для возврата в главное меню"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="◀ В главное меню",
#         callback_data="back_to_main"
#     ))
#     return builder.as_markup()

# def get_after_analysis_keyboard(user_paid: bool = False):
#     """Клавиатура после анализа"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="🔄 Новый анализ",
#         callback_data="start_analysis"
#     ))
#     if not user_paid:
#         builder.add(types.InlineKeyboardButton(
#             text="💎 Открыть полный анализ",
#             callback_data="show_payment"
#         ))
#     builder.add(types.InlineKeyboardButton(
#         text="💬 Задать вопрос",
#         callback_data="ask_question"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="◀ В меню",
#         callback_data="back_to_main"
#     ))
#     builder.adjust(1)
#     return builder.as_markup()

# def get_chat_keyboard():
#     """Клавиатура для режима чата"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="◀ Выйти из чата",
#         callback_data="back_to_main"
#     ))
#     return builder.as_markup()

# def get_admin_approve_keyboard(user_id: int, photo_hash: str):
#     """Клавиатура для админа для подтверждения/отклонения чека"""
#     builder = InlineKeyboardBuilder()
#     builder.add(types.InlineKeyboardButton(
#         text="✅ Подтвердить оплату",
#         callback_data=f"approve_{user_id}_{photo_hash}"
#     ))
#     builder.add(types.InlineKeyboardButton(
#         text="❌ Отклонить",
#         callback_data=f"reject_{user_id}"
#     ))
#     builder.adjust(1)
#     return builder.as_markup()

# # ==================== ТЕСТОВЫЕ КОМАНДЫ ====================

# @dp.message(Command("testai"))
# async def cmd_testai(message: Message):
#     """Тест подключения к Gemini"""
#     try:
#         # Используем стабильную модель
#         model = genai.GenerativeModel('gemini-1.5-flash')
#         response = model.generate_content("Say hello in 3 words")
#         await message.answer(f"✅ Gemini работает! Ответ: {response.text}")
#     except Exception as e:
#         await message.answer(f"❌ Ошибка Gemini: {str(e)}\n\nТекст ошибки: {e}")
# @dp.message(Command("myphotos"))
# async def cmd_myphotos(message: Message):
#     """Показать список сохраненных фото пользователя"""
#     user_id = message.from_user.id
#     user_data = get_user_data(user_id)
    
#     if not user_data.get("photos"):
#         await message.answer("📸 У тебя пока нет сохраненных фото")
#         return
    
#     text = "📸 <b>Твои сохраненные фото:</b>\n\n"
#     for i, photo_path in enumerate(user_data["photos"][-5:], 1):
#         text += f"{i}. {os.path.basename(photo_path)}\n"
    
#     await message.answer(text, parse_mode="HTML")

# @dp.message(Command("mystatus"))
# async def cmd_status(message: Message):
#     """Проверка статуса пользователя"""
#     user_id = message.from_user.id
#     user_data = get_user_data(user_id)
    
#     status_text = (
#         f"📊 <b>Твой статус:</b>\n\n"
#         f"🆔 ID: {user_id}\n"
#         f"💎 Premium: {'✅ Да' if user_data.get('paid') else '❌ Нет'}\n"
#         f"👤 Пол: {user_data.get('gender', 'не указан')}\n"
#         f"📅 Возраст: {user_data.get('age_group', 'не указан')}\n"
#         f"📸 Анализов в истории: {len(user_data.get('analysis_history', []))}\n"
#     )
    
#     if user_data.get("pending_analysis"):
#         status_text += f"⏳ Есть сохраненный анализ для отправки после оплаты"
    
#     await message.answer(status_text, parse_mode="HTML")

# # ==================== ОБРАБОТЧИКИ КОМАНД ====================

# @dp.message(Command("start"))
# async def cmd_start(message: Message):
#     """Приветственное сообщение"""
#     user_id = message.from_user.id
#     user_data = get_user_data(user_id)
#     user_data["user_id"] = user_id
    
#     welcome_text = (
#         "✨ <b>BELLEZA AI — твой персональный AI-стилист</b> ✨\n\n"
#         "Я помогу тебе:\n"
#         "• 🔍 Проанализировать внешность по фото\n"
#         "• 🎭 Определить твой главный архетип\n"
#         "• 💄 Подобрать идеальный макияж\n"
#         "• 👗 Найти свой уникальный стиль\n\n"
#         "👇 <b>Выбери действие:</b>"
#     )
#     await message.answer(welcome_text, reply_markup=get_start_keyboard(), parse_mode="HTML")

# @dp.message(Command("premium"))
# async def cmd_premium(message: Message):
#     """Информация о Premium"""
#     await show_payment_info(message)

# # ==================== ОБРАБОТЧИКИ CALLBACK ====================

# @dp.callback_query(F.data == "start_analysis")
# async def start_analysis(callback: CallbackQuery, state: FSMContext):
#     """
#     Начало анализа - сначала запрос пола, потом возраста, потом фото
#     """
#     await callback.message.edit_text(
#         "📝 <b>Шаг 1 из 3: Выбери свой пол</b>\n\n"
#         "Это поможет мне дать более точные рекомендации.",
#         parse_mode="HTML"
#     )
#     await callback.message.answer(
#         "👇 Твой пол:",
#         reply_markup=get_gender_keyboard()
#     )
#     await state.set_state(BeautyAnalysis.waiting_for_gender)
#     await callback.answer()

# @dp.callback_query(F.data == "ask_question")
# async def ask_question(callback: CallbackQuery, state: FSMContext):
#     """Режим вопрос-ответ"""
#     await callback.message.edit_text(
#         "💬 <b>Режим AI-помощника</b>\n\n"
#         "Задавай любые вопросы о красоте, стиле, макияже!\n"
#         "Я отвечу как профессиональный стилист.\n\n"
#         "Просто напиши сообщение, а когда захочешь выйти - нажми кнопку ниже.",
#         parse_mode="HTML",
#         reply_markup=get_chat_keyboard()
#     )
#     await state.set_state(BeautyAnalysis.free_chat)
#     await callback.answer()

# @dp.callback_query(F.data == "how_it_works")
# async def how_it_works(callback: CallbackQuery):
#     """Как это работает"""
#     text = (
#         "❓ <b>Как работает BELLEZA AI</b>\n\n"
#         "1️⃣ Нажимаешь «Начать анализ»\n"
#         "2️⃣ Выбираешь пол и возраст\n"
#         "3️⃣ Загружаешь фото\n"
#         "4️⃣ Получаешь БЕСПЛАТНЫЙ базовый анализ:\n"
#         "   • Форма лица\n"
#         "   • Ключевые черты\n"
#         "   • Твой вайб\n\n"
#         "💎 <b>Premium (299₽):</b>\n"
#         "• Твой главный архетип\n"
#         "• Персональные техники макияжа\n"
#         "• Идеальные оттенки\n"
#         "• Примеры образов\n"
#         "• Как выглядеть в соцсетях\n\n"
#         "Оплата по QR-коду, после оплаты отправляешь чек на проверку"
#     )
#     await callback.message.edit_text(text, reply_markup=get_back_to_main_keyboard(), parse_mode="HTML")
#     await callback.answer()

# @dp.callback_query(F.data == "show_payment")
# async def show_payment(callback: CallbackQuery):
#     """Показать информацию об оплате"""
#     await show_payment_info(callback.message)

# async def show_payment_info(message: Message):
#     """Отображение информации об оплате"""
#     user_id = message.from_user.id
#     if is_user_paid(user_id):
#         text = "✅ <b>У тебя уже есть Premium!</b>\n\nМожешь загружать фото для полного анализа."
#         builder = get_back_to_main_keyboard()
#     else:
#         text = (
#             "💎 <b>Premium — 299₽</b> 💎\n\n"
#             "Что входит:\n"
#             "• Твой главный архетип\n"
#             "• Персональные техники макияжа\n"
#             "• Идеальные оттенки\n"
#             "• Примеры образов\n"
#             "• Как выглядеть в соцсетях\n\n"
#             "💰 Разово, навсегда!\n\n"
#             "👇 <b>Как оплатить:</b>\n"
#             "1. Нажми «Получить QR-код»\n"
#             "2. Оплати 299₽\n"
#             "3. Отправь скриншот/чек\n"
#             "4. После проверки Premium активируется"
#         )
#         builder = get_payment_keyboard()
    
#     await message.answer(text, reply_markup=builder, parse_mode="HTML")

# @dp.callback_query(F.data == "get_qr")
# async def get_qr(callback: CallbackQuery):
#     """Отправка QR-кода для оплаты"""
#     try:
#         if os.path.exists(QR_CODE_PATH):
#             photo = FSInputFile(QR_CODE_PATH)
#             await callback.message.answer_photo(
#                 photo=photo,
#                 caption="📱 <b>QR-код для оплаты</b>\n\n"
#                         "1. Отсканируй код\n"
#                         "2. Оплати 299₽\n"
#                         "3. Нажми «Я оплатил(а)» и отправь скриншот/чек\n\n"
#                         "После проверки чека я активирую Premium!",
#                 parse_mode="HTML"
#             )
#         else:
#             await callback.message.answer(
#                 "❌ QR-код временно недоступен. Напиши @gnida для получения реквизитов."
#             )
#     except Exception as e:
#         logger.error(f"QR error: {e}")
#         await callback.message.answer("❌ Ошибка при загрузке QR-кода")
    
#     await callback.answer()

# @dp.callback_query(F.data == "send_receipt")
# async def send_receipt(callback: CallbackQuery, state: FSMContext):
#     """Пользователь готов отправить чек"""
#     await callback.message.answer(
#         "📸 <b>Отправь скриншот или фото чека об оплате</b>\n\n"
#         "Я передам его администратору для проверки.\n"
#         "Обычно проверка занимает несколько минут.",
#         parse_mode="HTML"
#     )
#     await state.set_state(BeautyAnalysis.waiting_for_receipt)
#     await callback.answer()

# @dp.callback_query(F.data.startswith("approve_"))
# async def approve_payment(callback: CallbackQuery):
#     """Админ подтверждает оплату"""
#     if callback.from_user.id != ADMIN_ID:
#         await callback.answer("Только админ может подтверждать оплату!", show_alert=True)
#         return
    
#     try:
#         # Парсим данные из callback_data
#         parts = callback.data.split("_")
#         user_id = int(parts[1])
        
#         # Получаем данные пользователя
#         user_data = get_user_data(user_id)
        
#         # Активируем Premium
#         user_data["paid"] = True
#         logger.info(f"✅ Premium активирован для пользователя {user_id}")
        
#         # Проверяем, есть ли сохраненный анализ
#         pending_analysis = user_data.get("pending_analysis")
        
#         # Отправляем уведомление пользователю
#         try:
#             if pending_analysis:
#                 # Если есть сохраненный анализ, отправляем его сразу
#                 analysis = pending_analysis
                
#                 gender_text = "девушка" if analysis.get("gender") == "female" else "парень" if analysis.get("gender") == "male" else "человек"
#                 age_group = analysis.get("age_group", "не указан")
                
#                 full_text = (
#                     f"✅ <b>Оплата подтверждена! Вот твой полный анализ:</b>\n\n"
#                     f"🔬 <b>Анализ для {gender_text} {age_group}</b>\n\n"
#                     f"🧬 <b>Форма лица:</b> {analysis['face_analysis']['shape']}\n\n"
#                     f"✨ <b>Ключевые черты:</b>\n"
#                 )
#                 for feature in analysis['face_analysis']['key_features']:
#                     full_text += f"• {feature}\n"
                
#                 full_text += f"\n⚡️ <b>Энергетика:</b> {analysis['face_analysis']['vibe']}\n"
#                 full_text += "\n—\n\n"
#                 full_text += f"🎭 <b>ГЛАВНЫЙ АРХЕТИП: {analysis['archetypes']['main']['name']}</b>\n"
#                 full_text += f"📝 {analysis['archetypes']['main']['desc']}\n"
#                 full_text += f"⚡️ Энергия: {analysis['archetypes']['main']['energy']}\n\n"
                
#                 full_text += "💄 <b>МАКИЯЖ</b>\n"
#                 full_text += f"🎯 Акцент на: {', '.join(analysis['makeup']['accent_zones'])}\n"
#                 full_text += f"🔧 Техники: {', '.join(analysis['makeup']['recommended_techniques'])}\n"
#                 full_text += f"🎨 Твои оттенки: {', '.join(analysis['makeup']['colors'])}\n"
#                 full_text += f"🍂 Цветотип: {analysis['makeup']['season']}\n\n"
                
#                 full_text += "👗 <b>СТИЛЬ</b>\n"
#                 full_text += "Примеры образов:\n"
#                 for ex in analysis['style']['clothes_examples']:
#                     full_text += f"• {ex}\n"
                
#                 full_text += "\n📱 <b>СОЦСЕТИ</b>\n"
#                 full_text += f"Твоя эстетика: {analysis['social_media']['esthetic']}\n"
#                 full_text += f"{analysis['social_media']['esthetic_desc']}\n"
#                 full_text += "Советы для Reels:\n"
#                 for tip in analysis['social_media']['reels_tips']:
#                     full_text += f"• {tip}\n"
                
#                 await bot.send_message(user_id, full_text, parse_mode="HTML")
                
#                 # Очищаем сохраненный анализ
#                 user_data["pending_analysis"] = None
                
#             else:
#                 # Если нет сохраненного анализа, просто уведомляем
#                 await bot.send_message(
#                     user_id,
#                     "✅ <b>Оплата подтверждена!</b>\n\n"
#                     "Поздравляю! У тебя активирован Premium.\n"
#                     "Теперь загрузи фото, чтобы получить полный анализ!",
#                     parse_mode="HTML"
#                 )
                
#             logger.info(f"✅ Уведомление отправлено пользователю {user_id}")
            
#         except Exception as e:
#             logger.error(f"❌ Ошибка при отправке уведомления пользователю {user_id}: {e}")
        
#         # Отвечаем админу
#         await callback.message.edit_caption(
#             caption="✅ Оплата подтверждена. Premium активирован, уведомление отправлено пользователю."
#         )
#         await callback.answer("Оплата подтверждена!")
        
#     except Exception as e:
#         logger.error(f"❌ Ошибка в approve_payment: {e}")
#         await callback.answer("Произошла ошибка при подтверждении", show_alert=True)

# @dp.callback_query(F.data.startswith("reject_"))
# async def reject_payment(callback: CallbackQuery):
#     """Админ отклоняет чек"""
#     if callback.from_user.id != ADMIN_ID:
#         await callback.answer("Только админ может отклонять чеки!", show_alert=True)
#         return
    
#     user_id = int(callback.data.split("_")[1])
    
#     # Отправляем уведомление пользователю
#     await bot.send_message(
#         user_id,
#         "❌ <b>Чек не прошел проверку</b>\n\n"
#         "Возможно, проблема с оплатой или скриншотом.\n"
#         "Попробуй еще раз или свяжись с @gnida",
#         parse_mode="HTML"
#     )
    
#     await callback.message.edit_caption(
#         caption="❌ Чек отклонен. Пользователю отправлено уведомление."
#     )
#     await callback.answer("Чек отклонен")

# @dp.callback_query(F.data == "back_to_main")
# async def back_to_main(callback: CallbackQuery, state: FSMContext):
#     """Возврат на главный экран"""
#     await state.clear()
    
#     # Убираем клавиатуру, если она была
#     await callback.message.answer(
#         "🔙 Возврат в главное меню",
#         reply_markup=types.ReplyKeyboardRemove()
#     )
    
#     await cmd_start(callback.message)
#     await callback.answer()

# # ==================== ОБРАБОТЧИКИ СООБЩЕНИЙ ====================

# @dp.message(BeautyAnalysis.waiting_for_gender)
# async def handle_gender(message: Message, state: FSMContext):
#     """Обработка выбора пола (шаг 1)"""
#     gender_map = {
#         "👩 Женский": "female",
#         "👨 Мужской": "male",
#         "⚡ Не указывать": "unspecified"
#     }
    
#     selected_gender = gender_map.get(message.text)
    
#     if selected_gender:
#         await state.update_data(gender=selected_gender)
        
#         # Сохраняем в БД
#         user_data = get_user_data(message.from_user.id)
#         user_data["gender"] = selected_gender
        
#         # Переходим к шагу 2 - выбор возраста
#         await message.answer(
#             "📅 <b>Шаг 2 из 3: Твой возраст?</b>\n\n"
#             "Выбери возрастную группу:",
#             parse_mode="HTML",
#             reply_markup=get_age_keyboard()
#         )
#         await state.set_state(BeautyAnalysis.waiting_for_age)
#     else:
#         await message.answer(
#             "Пожалуйста, выбери пол из предложенных вариантов:",
#             reply_markup=get_gender_keyboard()
#         )

# @dp.message(BeautyAnalysis.waiting_for_age)
# async def handle_age(message: Message, state: FSMContext):
#     """Обработка выбора возраста (шаг 2)"""
#     # Очищаем текст от эмодзи для проверки
#     age_text = message.text.replace("📱 ", "").replace("🌟 ", "").replace("✨ ", "").replace("👑 ", "")
    
#     valid_ages = ["до 17 лет", "17-35 лет", "36-60 лет", "60+ лет"]
    
#     if age_text in valid_ages:
#         await state.update_data(age_group=age_text)
        
#         # Сохраняем в БД
#         user_data = get_user_data(message.from_user.id)
#         user_data["age_group"] = age_text
        
#         # Переходим к шагу 3 - загрузка фото
#         await message.answer(
#             "📸 <b>Шаг 3 из 3: Отправь фото</b>\n\n"
#             "📌 Желательно без макияжа\n"
#             "📌 При хорошем освещении\n"
#             "📌 Лицо должно быть хорошо видно",
#             parse_mode="HTML",
#             reply_markup=types.ReplyKeyboardRemove()
#         )
#         await state.set_state(BeautyAnalysis.waiting_for_photo)
#     else:
#         await message.answer(
#             "Пожалуйста, выбери возраст из вариантов:",
#             reply_markup=get_age_keyboard()
#         )

# @dp.message(BeautyAnalysis.free_chat)
# async def handle_free_chat(message: Message, state: FSMContext):
#     """Свободный чат с AI"""
#     user_data = get_user_data(message.from_user.id)
#     user_data["user_id"] = message.from_user.id
    
#     # Показываем "печатает..."
#     await bot.send_chat_action(message.chat.id, action="typing")
    
#     # Получаем ответ от Gemini
#     response = await gemini_chat_response(message.text, user_data)
    
#     await message.answer(response, parse_mode="HTML")

# @dp.message(BeautyAnalysis.waiting_for_receipt, F.photo)
# async def handle_receipt(message: Message, state: FSMContext):
#     """Получение чека от пользователя и пересылка админу"""
#     user_id = message.from_user.id
    
#     # Получаем фото чека
#     photo = message.photo[-1]
#     file_id = photo.file_id
    
#     # Формируем информацию о пользователе
#     user_info = (
#         f"👤 <b>Новый чек на проверку</b>\n\n"
#         f"ID: {user_id}\n"
#         f"Username: @{message.from_user.username or 'нет'}\n"
#         f"Имя: {message.from_user.full_name}\n"
#     )
    
#     # Если есть данные о поле и возрасте, добавляем их
#     user_data = get_user_data(user_id)
#     if user_data.get("gender"):
#         gender_text = "👩 Женский" if user_data["gender"] == "female" else "👨 Мужской" if user_data["gender"] == "male" else "⚡ Не указан"
#         user_info += f"Пол: {gender_text}\n"
#     if user_data.get("age_group"):
#         user_info += f"Возраст: {user_data['age_group']}\n"
    
#     # Сохраняем фото чека (для истории)
#     timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
#     filename = f"receipt_{user_id}_{timestamp}.jpg"
#     filepath = os.path.join(PHOTOS_DIR, filename)
    
#     try:
#         file = await bot.get_file(file_id)
#         await bot.download_file(file.file_path, destination=filepath)
#         logger.info(f"✅ Чек сохранен: {filepath}")
#     except Exception as e:
#         logger.error(f"Ошибка при сохранении чека: {e}")
    
#     # Отправляем админу
#     await bot.send_photo(
#         ADMIN_ID,
#         photo.file_id,
#         caption=user_info,
#         parse_mode="HTML",
#         reply_markup=get_admin_approve_keyboard(user_id, "receipt")
#     )
    
#     await message.answer(
#         "✅ <b>Чек отправлен на проверку!</b>\n\n"
#         "Администратор проверит оплату в ближайшее время.\n"
#         "Как только оплата подтвердится, я пришлю уведомление.",
#         parse_mode="HTML"
#     )
#     await state.clear()

# @dp.message(BeautyAnalysis.waiting_for_photo, F.photo)
# async def handle_photo(message: Message, state: FSMContext):
#     """Обработка фото с анализом и СОХРАНЕНИЕМ на диск"""
#     user_id = message.from_user.id
#     user_data_state = await state.get_data()
    
#     gender = user_data_state.get('gender', 'unspecified')
#     age_group = user_data_state.get('age_group', 'не указан')
    
#     # Сохраняем в БД
#     db_user = get_user_data(user_id)
#     db_user["gender"] = gender
#     db_user["age_group"] = age_group
    
#     await state.set_state(BeautyAnalysis.processing_photo)
    
#     # Получаем фото
#     photo = message.photo[-1]
#     file_id = photo.file_id
#     file_unique_id = photo.file_unique_id
    
#     # Проверяем кэш
#     cached = get_cached_analysis(user_id, file_unique_id)
    
#     processing_msg = await message.answer(
#         "🔄 <b>BELLEZA AI анализирует твою внешность...</b>\n\n"
#         "⏳ Это займет несколько секунд",
#         parse_mode="HTML"
#     )
    
#     # СОХРАНЯЕМ ФОТО НА ДИСК
#     timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
#     filename = f"{user_id}_{timestamp}.jpg"
#     filepath = os.path.join(PHOTOS_DIR, filename)
    
#     try:
#         file = await bot.get_file(file_id)
#         await bot.download_file(file.file_path, destination=filepath)
#         logger.info(f"✅ Фото сохранено: {filepath}")
        
#         # Добавляем в список фото пользователя
#         if filepath not in db_user.get("photos", []):
#             db_user.setdefault("photos", []).append(filepath)
#             # Оставляем только последние 10 фото
#             if len(db_user["photos"]) > 10:
#                 db_user["photos"] = db_user["photos"][-10:]
#     except Exception as e:
#         logger.error(f"Ошибка при сохранении фото: {e}")
#         filepath = None
    
#     if cached and not cached.get("is_fallback"):
#         analysis = cached
#         await processing_msg.edit_text("✅ Анализ найден в истории!")
#     else:
#         # Скачиваем фото для анализа (в память)
#         file = await bot.get_file(file_id)
#         file_path = file.file_path
#         photo_bytes = await bot.download_file(file_path)
        
#         # Делаем анализ
#         analysis = await gemini_analyze_face(photo_bytes.read(), gender, age_group)
#         save_analysis(user_id, analysis, file_unique_id, filepath)
    
#     user_paid = is_user_paid(user_id)
    
#     # Формируем базовый ответ (доступен всем)
#     gender_text = "девушка" if gender == "female" else "парень" if gender == "male" else "человек"
    
#     base_text = (
#         f"🔬 <b>Базовый анализ для {gender_text} {age_group}</b>\n\n"
#         f"🧬 <b>Форма лица:</b> {analysis['face_analysis']['shape']}\n\n"
#         f"✨ <b>Ключевые черты:</b>\n"
#     )
#     for feature in analysis['face_analysis']['key_features']:
#         base_text += f"• {feature}\n"
    
#     base_text += f"\n⚡️ <b>Энергетика:</b> {analysis['face_analysis']['vibe']}\n"
    
#     if user_paid:
#         # ПОЛНЫЙ АНАЛИЗ для Premium
#         full_text = base_text + "\n"
#         full_text += "—\n\n"
#         full_text += f"🎭 <b>ГЛАВНЫЙ АРХЕТИП: {analysis['archetypes']['main']['name']}</b>\n"
#         full_text += f"📝 {analysis['archetypes']['main']['desc']}\n"
#         full_text += f"⚡️ Энергия: {analysis['archetypes']['main']['energy']}\n\n"
        
#         full_text += "💄 <b>МАКИЯЖ</b>\n"
#         full_text += f"🎯 Акцент на: {', '.join(analysis['makeup']['accent_zones'])}\n"
#         full_text += f"🔧 Техники: {', '.join(analysis['makeup']['recommended_techniques'])}\n"
#         full_text += f"🎨 Твои оттенки: {', '.join(analysis['makeup']['colors'])}\n"
#         full_text += f"🍂 Цветотип: {analysis['makeup']['season']}\n\n"
        
#         full_text += "👗 <b>СТИЛЬ</b>\n"
#         full_text += "Примеры образов:\n"
#         for ex in analysis['style']['clothes_examples']:
#             full_text += f"• {ex}\n"
        
#         full_text += "\n📱 <b>СОЦСЕТИ</b>\n"
#         full_text += f"Твоя эстетика: {analysis['social_media']['esthetic']}\n"
#         full_text += f"{analysis['social_media']['esthetic_desc']}\n"
#         full_text += "Советы для Reels:\n"
#         for tip in analysis['social_media']['reels_tips']:
#             full_text += f"• {tip}\n"
        
#         if analysis.get("is_fallback"):
#             full_text += "\n⚠️ <i>Анализ выполнен по базовому шаблону (временные трудности с API)</i>"
        
#         await processing_msg.edit_text(full_text, parse_mode="HTML")
#     else:
#         # Сохраняем полный анализ для отправки после оплаты
#         db_user["pending_analysis"] = analysis
        
#         base_text += "\n—\n"
#         base_text += "✨ <b>Хочешь получить ПОЛНЫЙ анализ?</b>\n\n"
#         base_text += "В Premium-версии ты узнаешь:\n"
#         base_text += "• Твой главный архетип\n"
#         base_text += "• Персональные техники макияжа\n"
#         base_text += "• Идеальные оттенки\n"
#         base_text += "• Примеры образов\n"
#         base_text += "• Как выглядеть в соцсетях\n\n"
#         base_text += "💰 Всего 299₽ разово!\n\n"
#         base_text += "Нажми «Premium» в меню для оплаты."
        
#         await processing_msg.edit_text(base_text, parse_mode="HTML")
    
#     # Предлагаем дальнейшие действия
#     await message.answer(
#         "👇 Что делаем дальше?",
#         reply_markup=get_after_analysis_keyboard(user_paid)
#     )
#     await state.clear()

# # --- Обработчик, если прислали не фото ---
# @dp.message(BeautyAnalysis.waiting_for_photo)
# async def handle_wrong_input(message: Message):
#     await message.answer(
#         "❌ Пожалуйста, отправьте фотографию в формате изображения.\n"
#         "Или нажми /start для возврата в меню."
#     )

# # --- Обработчик, если прислали не фото для чека ---
# @dp.message(BeautyAnalysis.waiting_for_receipt)
# async def handle_wrong_receipt(message: Message):
#     await message.answer(
#         "❌ Пожалуйста, отправь скриншот или фото чека.\n"
#         "Если хочешь отменить - нажми /start"
#     )

# # --- Обработчик всех остальных сообщений ---
# @dp.message()
# async def handle_any_message(message: Message):
#     """Обработка любых сообщений вне состояний"""
#     user_data = get_user_data(message.from_user.id)
#     user_data["user_id"] = message.from_user.id
    
#     # Показываем "печатает..."
#     await bot.send_chat_action(message.chat.id, action="typing")
    
#     # Получаем ответ от Gemini
#     response = await gemini_chat_response(message.text, user_data)
    
#     # Отправляем ответ (разбиваем если слишком длинный)
#     if len(response) > 4000:
#         parts = [response[i:i+4000] for i in range(0, len(response), 4000)]
#         for part in parts:
#             await message.answer(part, parse_mode="HTML")
#     else:
#         await message.answer(response, parse_mode="HTML")

# # ==================== ЗАПУСК БОТА ====================
# async def main():
#     """Запуск бота"""
#     logger.info("=" * 50)
#     logger.info("🚀 Запуск BELLEZA AI")
#     logger.info(f"🤖 Bot token: {BOT_TOKEN[:10]}...")
#     logger.info(f"🔑 Gemini API: {GEMINI_API_KEY[:10]}...")
#     logger.info(f"👤 Admin ID: {ADMIN_ID}")
#     logger.info(f"📁 Фото сохраняются в: {PHOTOS_DIR}")
#     logger.info("=" * 50)
    
#     await dp.start_polling(bot)

# if __name__ == "__main__":
#     asyncio.run(main())
