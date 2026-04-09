# 🐦 Конфигуратор Bluebird

ИИ-консультант по электронному оборудованию с интеграцией Yandex GPT и Chroma DB.

## 📋 Описание

Веб-приложение для поиска и конфигурации электронного оборудования с возможностью:
- 🔍 Поиск по артикулам (SAP Code, Part#, SKU Name)
- 💬 Общение с ИИ-консультантом на основе Yandex GPT
- ✅ Добавление товаров в корзину с указанием количества
- 📄 Экспорт спецификации в Excel
- 💰 Цены в USD

## 🚀 Установка и запуск

### Требования
- Python 3.10 или выше
- Yandex Cloud API ключ

### Установка

1. Клонируйте репозиторий:
```bash
git clone https://github.com/YOUR_USERNAME/bluebird-configurator.git
cd bluebird-configurator

2. Создайте виртуальное окружение:

bash
python -m venv rag_env
source rag_env/bin/activate  # Linux/Mac
# или
rag_env\Scripts\activate  # Windows

3. Установите зависимости:

bash
pip install -r requirements.txt

4. Настройте API ключи в файле app.py:

python
YANDEX_API_KEY = "ваш_api_ключ"
YANDEX_FOLDER_ID = "ваш_folder_id"

5. Запустите приложение:

bash
streamlit run app.py

Структура проекта

bluebird-configurator/
├── app.py                 # Основное приложение
├── requirements.txt       # Зависимости
├── .gitignore            # Игнорируемые файлы
├── README.md             # Документация
└── bluebird_signature.png # Логотип (опционально)

Технологии
Frontend: Streamlit
LLM: Yandex GPT
Vector DB: Chroma
Data Processing: Pandas
Excel Generation: OpenPyXL
