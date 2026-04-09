# app.py
# Веб-интерфейс "Конфигуратор Bluebird" - ИСПРАВЛЕНА РАБОТА КОРЗИНЫ ИЗ ЧАТА

import streamlit as st
import pandas as pd
import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
import requests
import re
import time
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from typing import List, Dict, Optional
import io
from datetime import datetime
from PIL import Image
import os

# ============ КОНФИГУРАЦИЯ СТРАНИЦЫ ============
st.set_page_config(
    page_title="Конфигуратор Bluebird",
    page_icon="🐦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============ КОНФИГУРАЦИЯ API ============
# Вместо прямого указания ключей
YANDEX_API_KEY = st.secrets["YANDEX_API_KEY"]
YANDEX_FOLDER_ID = st.secrets["YANDEX_FOLDER_ID"]


EMBEDDINGS_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding"
COMPLETION_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"

# ============ НАСТРОЙКА КОЛОНОК ============
COLUMN_MODEL_NAME = 0
COLUMN_SAP_CODE = 5
COLUMN_SKU_NAME = 6
COLUMN_DESCRIPTION = 9
COLUMN_LIST_PRICE = 10

HEADER_ROW = 0

# Инициализация сессии
if 'all_documents' not in st.session_state:
    st.session_state.all_documents = []
if 'collection' not in st.session_state:
    st.session_state.collection = None
if 'data_loaded' not in st.session_state:
    st.session_state.data_loaded = False
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'last_search_results' not in st.session_state:
    st.session_state.last_search_results = []
if 'specification_cart' not in st.session_state:
    st.session_state.specification_cart = []
if 'cart_quantities' not in st.session_state:
    st.session_state.cart_quantities = {}
if 'show_quantity_dialog' not in st.session_state:
    st.session_state.show_quantity_dialog = False
if 'pending_product' not in st.session_state:
    st.session_state.pending_product = None

# ============ ФУНКЦИИ ДЛЯ РАБОТЫ С КОРЗИНОЙ ============
def add_to_cart(product, quantity=1):
    """Добавление товара в корзину с указанным количеством"""
    product_id = product.get('part_number', '') or product.get('sku_name', '') or product.get('model_name', '')
    
    existing = None
    for i, p in enumerate(st.session_state.specification_cart):
        if p.get('part_number') == product_id:
            existing = i
            break
    
    if existing is not None:
        current_qty = st.session_state.specification_cart[existing]['quantity']
        new_qty = current_qty + quantity
        st.session_state.specification_cart[existing]['quantity'] = new_qty
        st.session_state.cart_quantities[product_id] = new_qty
        st.toast(f"✅ {product_id} - количество увеличено до {new_qty}", icon="➕")
    else:
        new_product = {
            'sap_code': product.get('sap_code', ''),
            'model_name': product.get('model_name', ''),
            'sku_name': product.get('sku_name', ''),
            'part_number': product_id,
            'description': product.get('description', ''),
            'price': product.get('price', 0),
            'quantity': quantity
        }
        st.session_state.specification_cart.append(new_product)
        st.session_state.cart_quantities[product_id] = quantity
        st.toast(f"✅ {product_id} добавлен в спецификацию (x{quantity})", icon="➕")
    
    # Принудительно обновляем интерфейс
    st.rerun()

def remove_from_cart(index):
    product = st.session_state.specification_cart[index]
    product_id = product.get('part_number', '')
    st.session_state.specification_cart.pop(index)
    if product_id in st.session_state.cart_quantities:
        del st.session_state.cart_quantities[product_id]
    st.toast(f"🗑️ {product_id} удален из спецификации", icon="❌")
    st.rerun()

def update_quantity(index, new_quantity):
    if index < len(st.session_state.specification_cart):
        st.session_state.specification_cart[index]['quantity'] = new_quantity
        product_id = st.session_state.specification_cart[index].get('part_number', '')
        st.session_state.cart_quantities[product_id] = new_quantity
        st.rerun()

def clear_cart():
    st.session_state.specification_cart = []
    st.session_state.cart_quantities = {}
    st.toast("Корзина очищена", icon="🧹")
    st.rerun()

def show_quantity_modal(product):
    """Показать модальное окно для ввода количества"""
    st.session_state.pending_product = product
    st.session_state.show_quantity_dialog = True
    st.rerun()

# ============ КЛАСС ЭМБЕДДИНГОВ ============
class YandexEmbeddingFunction(EmbeddingFunction):
    def __init__(self, api_key: str, folder_id: str):
        self.api_key = api_key
        self.folder_id = folder_id
    
    def __call__(self, input: Documents) -> Embeddings:
        embeddings = []
        for text in input:
            embedding = self._get_embedding(text)
            embeddings.append(embedding)
            time.sleep(0.1)
        return embeddings
    
    def _get_embedding(self, text: str) -> List[float]:
        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "Content-Type": "application/json",
            "x-folder-id": self.folder_id
        }
        
        text = text[:2000]
        data = {
            "modelUri": f"emb://{self.folder_id}/text-search-doc/latest",
            "text": text
        }
        
        try:
            response = requests.post(EMBEDDINGS_URL, headers=headers, json=data, timeout=60)
            response.raise_for_status()
            return response.json()['embedding']
        except Exception as e:
            st.error(f"Ошибка эмбеддинга: {e}")
            return [0.0] * 256

# ============ YANDEX GPT ============
def ask_yandex_gpt(prompt: str) -> str:
    headers = {
        "Authorization": f"Api-Key {YANDEX_API_KEY}",
        "Content-Type": "application/json"
    }
    
    data = {
        "modelUri": f"gpt://{YANDEX_FOLDER_ID}/yandexgpt-lite/latest",
        "completionOptions": {
            "stream": False,
            "temperature": 0.1,
            "maxTokens": 2000
        },
        "messages": [
            {
                "role": "system",
                "text": "Ты консультант по электронике. Отвечай ТОЛЬКО на основе данных из контекста. Все цены указывай в USD. Будь вежливым и профессиональным."
            },
            {
                "role": "user",
                "text": prompt
            }
        ]
    }
    
    try:
        response = requests.post(COMPLETION_URL, headers=headers, json=data, timeout=120)
        response.raise_for_status()
        return response.json()['result']['alternatives'][0]['message']['text']
    except Exception as e:
        st.error(f"Ошибка Yandex GPT: {e}")
        return "Извините, произошла ошибка при обращении к Yandex GPT."

# ============ ЗАГРУЗКА ПРАЙС-ЛИСТА ============
def load_price_list(file_path: str) -> List[Dict]:
    try:
        df = pd.read_excel(file_path, header=None)
        
        documents = []
        start_row = HEADER_ROW + 1
        
        for idx in range(start_row, len(df)):
            row = df.iloc[idx]
            
            if all(pd.isna(val) for val in row[:5]):
                continue
            
            model_name = ""
            if COLUMN_MODEL_NAME < len(row) and pd.notna(row[COLUMN_MODEL_NAME]):
                model_name = str(row[COLUMN_MODEL_NAME]).strip()
            
            sap_code = ""
            if COLUMN_SAP_CODE < len(row) and pd.notna(row[COLUMN_SAP_CODE]):
                sap_code = str(row[COLUMN_SAP_CODE]).strip()
            
            sku_name = ""
            if COLUMN_SKU_NAME < len(row) and pd.notna(row[COLUMN_SKU_NAME]):
                sku_name = str(row[COLUMN_SKU_NAME]).strip()
            
            description = ""
            if COLUMN_DESCRIPTION < len(row) and pd.notna(row[COLUMN_DESCRIPTION]):
                description = str(row[COLUMN_DESCRIPTION]).strip()
            
            price = 0
            if COLUMN_LIST_PRICE < len(row) and pd.notna(row[COLUMN_LIST_PRICE]):
                try:
                    price_str = str(row[COLUMN_LIST_PRICE]).replace(' ', '').replace('$', '').replace('USD', '').strip()
                    numbers = re.findall(r'[\d]+\.?[\d]*', price_str)
                    if numbers:
                        price = float(numbers[0])
                except:
                    pass
            
            part_number = sku_name if sku_name and sku_name != 'nan' else model_name
            
            if not part_number or part_number == 'nan' or len(part_number) < 2:
                continue
            
            search_text = f"""
MODEL NAME: {model_name}
SAP CODE: {sap_code}
SKU NAME: {sku_name}
DESCRIPTION: {description}
PRICE: {price} USD
"""
            
            documents.append({
                'id': f"row_{idx}",
                'text': search_text,
                'metadata': {
                    'model_name': model_name if model_name != 'nan' else '',
                    'sap_code': sap_code if sap_code != 'nan' else '',
                    'sku_name': sku_name if sku_name != 'nan' else '',
                    'part_number': part_number,
                    'description': description,
                    'price': price
                }
            })
        
        return documents
        
    except Exception as e:
        st.error(f"Ошибка загрузки: {e}")
        return []

# ============ СОЗДАНИЕ ВЕКТОРНОЙ БАЗЫ ============
def create_chroma_collection(documents: List[Dict]):
    try:
        client = chromadb.Client()
        
        try:
            client.delete_collection("electronics")
        except:
            pass
        
        embedding_fn = YandexEmbeddingFunction(YANDEX_API_KEY, YANDEX_FOLDER_ID)
        collection = client.create_collection(
            name="electronics",
            embedding_function=embedding_fn
        )
        
        batch_size = 20
        for i in range(0, len(documents), batch_size):
            batch = documents[i:i+batch_size]
            collection.add(
                ids=[d['id'] for d in batch],
                documents=[d['text'] for d in batch],
                metadatas=[d['metadata'] for d in batch]
            )
        
        return collection
        
    except Exception as e:
        st.error(f"Ошибка создания базы: {e}")
        return None

# ============ ПОИСК ============
def exact_search(query: str) -> List[Dict]:
    if not st.session_state.all_documents:
        return []
    
    query_lower = query.lower().strip()
    results = []
    
    for doc in st.session_state.all_documents:
        meta = doc['metadata']
        
        if query_lower in meta.get('model_name', '').lower():
            results.append(meta)
            continue
        if query_lower in meta.get('sap_code', '').lower():
            results.append(meta)
            continue
        if query_lower in meta.get('sku_name', '').lower():
            results.append(meta)
            continue
        if query_lower in meta.get('description', '').lower():
            results.append(meta)
            continue
    
    return results

def smart_search(query: str) -> tuple[str, List[Dict]]:
    exact_results = exact_search(query)
    
    try:
        vector_results = st.session_state.collection.query(
            query_texts=[query],
            n_results=10
        )
    except:
        vector_results = {'documents': [[]], 'metadatas': [[]]}
    
    seen_models = set()
    sources = []
    
    for meta in exact_results:
        part = meta.get('part_number', '')
        if part not in seen_models:
            seen_models.add(part)
            sources.append(meta)
    
    if vector_results['metadatas'] and vector_results['metadatas'][0]:
        for meta in vector_results['metadatas'][0]:
            part = meta.get('part_number', '')
            if part not in seen_models:
                seen_models.add(part)
                sources.append(meta)
    
    if not sources:
        return "Ничего не найдено. Попробуйте другой запрос.", []
    
    context_parts = []
    for i, s in enumerate(sources[:10], 1):
        context_parts.append(f"""
ТОВАР {i}:
Model Name: {s.get('model_name', '')}
SAP CODE: {s.get('sap_code', '')}
SKU Name: {s.get('sku_name', '')}
Описание: {s.get('description', '')}
Цена: {s.get('price', 0)} USD
""")
    
    context = "\n".join(context_parts)
    
    prompt = f"""
Найди в контексте товары, соответствующие запросу.

КОНТЕКСТ:
{context}

ЗАПРОС: {query}

ОТВЕТЬ на русском языке, перечисли найденные товары с Model Name, SAP CODE, SKU Name, Description и ценой.
"""
    
    answer = ask_yandex_gpt(prompt)
    return answer, sources

# ============ ГЕНЕРАЦИЯ EXCEL ============
def generate_excel_specification(products: List[Dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Спецификация"
    
    header_font = Font(bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    headers = ["№ п/п", "Артикул (SAP number)", "Part#", "Description", "Цена (USD)", "Количество", "Сумма (USD)"]
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    
    total_sum = 0
    for idx, product in enumerate(products, 1):
        row_num = idx + 1
        
        ws.cell(row=row_num, column=1, value=idx).border = border
        
        sap_code = product.get('sap_code', '') or ''
        ws.cell(row=row_num, column=2, value=str(sap_code)).border = border
        
        part_number = product.get('part_number', '') or ''
        ws.cell(row=row_num, column=3, value=str(part_number)).border = border
        
        description = product.get('description', '') or ''
        cell = ws.cell(row=row_num, column=4, value=str(description))
        cell.border = border
        cell.alignment = Alignment(wrap_text=True)
        
        price = float(product.get('price', 0))
        cell = ws.cell(row=row_num, column=5, value=price)
        cell.border = border
        cell.number_format = '#,##0.00'
        
        quantity = int(product.get('quantity', 1))
        ws.cell(row=row_num, column=6, value=quantity).border = border
        
        sum_val = price * quantity
        cell = ws.cell(row=row_num, column=7, value=sum_val)
        cell.border = border
        cell.number_format = '#,##0.00'
        
        total_sum += sum_val
    
    last_row = len(products) + 2
    ws.cell(row=last_row, column=6, value="ИТОГО:").font = Font(bold=True)
    ws.cell(row=last_row, column=7, value=total_sum).font = Font(bold=True)
    ws.cell(row=last_row, column=7).number_format = '#,##0.00'
    
    column_widths = {'A': 8, 'B': 15, 'C': 25, 'D': 80, 'E': 15, 'F': 12, 'G': 15}
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width
    
    for row in range(2, len(products) + 2):
        ws.row_dimensions[row].height = 60
    
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = 'A2'
    
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()

# ============ ОТОБРАЖЕНИЕ ЛОГОТИПА ============
def display_logo():
    """Отображение логотипа Bluebird из внешнего файла"""
    logo_path = "bluebird_signature.png"
    
    if os.path.exists(logo_path):
        try:
            logo = Image.open(logo_path)
            logo.thumbnail((60, 60))
            st.image(logo, width=60)
        except Exception as e:
            st.error(f"Ошибка загрузки логотипа: {e}")
            st.markdown("""
            <div style="display: flex; align-items: center; gap: 10px;">
                <div style="font-size: 18px; font-weight: bold; color: #1E88E5;">Bluebird</div>
                <div style="font-size: 10px; color: #666;">A TSC Company</div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="display: flex; align-items: center; gap: 10px;">
            <div style="font-size: 18px; font-weight: bold; color: #1E88E5;">Bluebird</div>
            <div style="font-size: 10px; color: #666;">A TSC Company</div>
        </div>
        """, unsafe_allow_html=True)
        st.caption("(логотип не найден)")

# ============ ДИАЛОГ ВЫБОРА КОЛИЧЕСТВА ============
def quantity_dialog():
    """Модальное окно для ввода количества"""
    if st.session_state.show_quantity_dialog and st.session_state.pending_product:
        st.markdown("---")
        st.subheader("Добавление товара в спецификацию")
        
        product = st.session_state.pending_product
        st.info(f"**Товар:** {product.get('part_number', '')}\n\n**Цена:** {product.get('price', 0)} USD")
        
        col1, col2, col3 = st.columns([2, 1, 2])
        with col2:
            quantity = st.number_input("Количество:", min_value=1, max_value=999, value=1, step=1, key="quantity_input")
        
        col1, col2, col3, col4 = st.columns([1.5, 1, 1, 1.5])
        with col2:
            if st.button("Добавить", type="primary"):
                add_to_cart(product, quantity)
                st.session_state.show_quantity_dialog = False
                st.session_state.pending_product = None
                st.rerun()
        with col3:
            if st.button("Отмена"):
                st.session_state.show_quantity_dialog = False
                st.session_state.pending_product = None
                st.rerun()
        
        st.markdown("---")

# ============ ИНТЕРФЕЙС ============
def main():
    # Верхняя панель с логотипом
    col1, col2 = st.columns([3, 1])
    
    with col1:
        st.markdown("""
        <h3 style="margin: 0; padding: 0; color: #1E88E5; font-size: 24px;">
            Конфигуратор Bluebird
        </h3>
        <p style="margin: 0; padding: 0; color: #666; font-size: 12px;">
            ИИ-консультант по электронному оборудованию
        </p>
        """, unsafe_allow_html=True)
    
    with col2:
        display_logo()
    
    st.divider()
    
    # Боковая панель
    with st.sidebar:
        st.header("Загрузка данных")
        
        uploaded_file = st.file_uploader(
            "Загрузите Excel файл с прайс-листом",
            type=['xlsx', 'xls'],
            help="Файл должен содержать колонки: Model Name (A), SAP Code (F), SKU Name (G), Description (J), List Price (K)"
        )
        
        if uploaded_file is not None and not st.session_state.data_loaded:
            with st.spinner("Загрузка и обработка данных..."):
                with open("temp_price_list.xlsx", "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                documents = load_price_list("temp_price_list.xlsx")
                
                if documents:
                    st.session_state.all_documents = documents
                    st.session_state.collection = create_chroma_collection(documents)
                    st.session_state.data_loaded = True
                    st.success(f"Загружено {len(documents)} товаров!")
                    st.balloons()
                else:
                    st.error("Ошибка загрузки данных. Проверьте формат файла.")
        
        if st.session_state.data_loaded:
            st.info(f"В базе: {len(st.session_state.all_documents)} товаров")
            
            if st.button("Сбросить данные"):
                st.session_state.data_loaded = False
                st.session_state.all_documents = []
                st.session_state.collection = None
                st.session_state.chat_history = []
                st.session_state.last_search_results = []
                st.session_state.specification_cart = []
                st.session_state.cart_quantities = {}
                st.rerun()
        
        st.divider()
        
        # Корзина спецификации
        st.header("Корзина спецификации")
        st.caption(f"Товаров: {len(st.session_state.specification_cart)}")
        
        if st.session_state.specification_cart:
            total = sum(p['price'] * p['quantity'] for p in st.session_state.specification_cart)
            st.metric("Общая сумма", f"{total:,.2f} USD")
            
            if st.button("Очистить корзину", use_container_width=True):
                clear_cart()
                st.rerun()
            
            if st.button("Экспортировать спецификацию", type="primary", use_container_width=True):
                if st.session_state.specification_cart:
                    excel_data = generate_excel_specification(st.session_state.specification_cart)
                    st.download_button(
                        label="Скачать Excel",
                        data=excel_data,
                        file_name=f"specification_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True
                    )
        else:
            st.info("Корзина пуста. Добавьте товары через кнопку '+'")
        
        st.divider()
        
        st.header("О программе")
        st.markdown("""
        **Возможности:**
        - Поиск по артикулам и описанию
        - Общение с ИИ-консультантом
        - Добавление товаров с указанием количества
        - Экспорт спецификации в Excel
        - Цены в USD
        
        **Примеры запросов:**
        - `SE4710` - поиск по DESCRIPTION
        - `S10` - поиск по Model Name
        - `26091` - поиск по SAP CODE
        - `S10-ANLD` - поиск по SKU Name
        """)
    
    # Диалог выбора количества
    quantity_dialog()
    
    # Основная область
    if not st.session_state.data_loaded:
        st.info("Загрузите Excel файл с прайс-листом в боковой панели, чтобы начать работу")
        
        with st.expander("Требуемая структура Excel файла"):
            st.markdown("""
            | Колонка | Буква | Содержание | Пример |
            |---------|-------|------------|--------|
            | 0 | A | Model Name | S10 |
            | 5 | F | SAP Code | 26091 |
            | 6 | G | SKU Name | S10-ANLD |
            | 9 | J | Description | S10; Qualcomm, Octa Core... |
            | 10 | K | List Price | 265.65 |
            """)
    else:
        # Вкладки
        tab1, tab2, tab3, tab4 = st.tabs(["Чат с консультантом", "Поиск товаров", "Корзина", "Спецификация"])
        
        # Вкладка 1: Чат
        with tab1:
            # Отображаем историю чата
            for message in st.session_state.chat_history:
                if message["role"] == "user":
                    with st.chat_message("user"):
                        st.write(message["content"])
                else:
                    with st.chat_message("assistant"):
                        st.write(message["content"])
                        
                        # Если в ответе есть товары, показываем кнопки добавления
                        if "sources" in message and message["sources"]:
                            st.write("---")
                            st.write("**Найденные товары:**")
                            
                            for i, s in enumerate(message["sources"][:5], 1):
                                col1, col2 = st.columns([3, 1])
                                with col1:
                                    st.write(f"**{i}. {s.get('part_number', 'Неизвестно')}** — {s.get('price', 0)} USD")
                                    st.caption(f"{s.get('description', '')[:100]}...")
                                with col2:
                                    if st.button(f"Добавить в корзину", key=f"chat_add_{message['timestamp']}_{i}"):
                                        show_quantity_modal(s)
            
            # Поле ввода нового сообщения
            if prompt := st.chat_input("Задайте вопрос о товарах..."):
                # Добавляем сообщение пользователя
                st.chat_message("user").write(prompt)
                st.session_state.chat_history.append({"role": "user", "content": prompt})
                
                # Получаем ответ от ИИ
                with st.chat_message("assistant"):
                    with st.spinner("Поиск в базе данных..."):
                        answer, sources = smart_search(prompt)
                        st.write(answer)
                        
                        if sources:
                            st.write("---")
                            st.write("**Найденные товары:**")
                            
                            # Сохраняем источники в истории
                            sources_for_history = []
                            for i, s in enumerate(sources[:5], 1):
                                col1, col2 = st.columns([3, 1])
                                with col1:
                                    st.write(f"**{i}. {s.get('part_number', 'Неизвестно')}** — {s.get('price', 0)} USD")
                                    st.caption(f"{s.get('description', '')[:100]}...")
                                with col2:
                                    if st.button(f"Добавить в корзину", key=f"chat_new_{i}"):
                                        show_quantity_modal(s)
                                sources_for_history.append(s)
                            
                            # Сохраняем ответ в историю с источниками
                            st.session_state.chat_history.append({
                                "role": "assistant", 
                                "content": answer,
                                "sources": sources_for_history,
                                "timestamp": datetime.now().strftime("%Y%m%d%H%M%S%f")
                            })
                        else:
                            st.session_state.chat_history.append({"role": "assistant", "content": answer})
                        
                        st.rerun()
        
        # Вкладка 2: Поиск товаров
        with tab2:
            st.subheader("Расширенный поиск товаров")
            
            col1, col2 = st.columns([3, 1])
            with col1:
                search_query = st.text_input("Введите запрос:", placeholder="Например: SE4710, S10, 26091...", key="search_input")
            with col2:
                search_button = st.button("Искать", type="primary", use_container_width=True)
            
            if search_button or search_query:
                with st.spinner("Поиск..."):
                    if search_query:
                        answer, sources = smart_search(search_query)
                        st.session_state.last_search_results = sources
                    else:
                        sources = [doc['metadata'] for doc in st.session_state.all_documents[:50]]
                        answer = f"Найдено {len(sources)} товаров"
                    
                    st.write(answer)
                    
                    if sources:
                        st.write("---")
                        st.write("### Результаты поиска")
                        
                        # Заголовки таблицы
                        col1, col2, col3, col4, col5, col6 = st.columns([1.5, 1.5, 1.5, 1, 2.5, 1])
                        with col1:
                            st.write("**Part#**")
                        with col2:
                            st.write("**Model Name**")
                        with col3:
                            st.write("**SAP Code**")
                        with col4:
                            st.write("**Цена**")
                        with col5:
                            st.write("**Description**")
                        with col6:
                            st.write("**Действие**")
                        
                        st.divider()
                        
                        for i, s in enumerate(sources[:30]):
                            col1, col2, col3, col4, col5, col6 = st.columns([1.5, 1.5, 1.5, 1, 2.5, 1])
                            with col1:
                                st.write(s.get('part_number', '')[:20])
                            with col2:
                                st.write(s.get('model_name', '')[:15])
                            with col3:
                                st.write(s.get('sap_code', '')[:15])
                            with col4:
                                st.write(f"{s.get('price', 0)} USD")
                            with col5:
                                desc = s.get('description', '')
                                desc_preview = desc[:80] + "..." if len(desc) > 80 else desc
                                st.write(desc_preview)
                            with col6:
                                if st.button("+", key=f"search_add_{i}", help="Добавить в спецификацию"):
                                    show_quantity_modal(s)
                                    st.rerun()
                            
                            if len(s.get('description', '')) > 80:
                                with st.expander(f"Полное описание {s.get('part_number', '')}"):
                                    st.write(s.get('description', ''))
        
        # Вкладка 3: Корзина
        with tab3:
            st.subheader("Корзина спецификации")
            
            if not st.session_state.specification_cart:
                st.info("Корзина пуста. Добавьте товары через кнопку '+'")
            else:
                st.write("### Товары в корзине")
                
                # Заголовки
                col1, col2, col3, col4, col5, col6, col7 = st.columns([1.5, 1.5, 1.5, 2.5, 1, 1.5, 1])
                with col1:
                    st.write("**Part#**")
                with col2:
                    st.write("**Model Name**")
                with col3:
                    st.write("**SAP Code**")
                with col4:
                    st.write("**Description**")
                with col5:
                    st.write("**Цена**")
                with col6:
                    st.write("**Количество**")
                with col7:
                    st.write("**Сумма**")
                
                st.divider()
                
                total = 0
                for i, product in enumerate(st.session_state.specification_cart):
                    col1, col2, col3, col4, col5, col6, col7 = st.columns([1.5, 1.5, 1.5, 2.5, 1, 1.5, 1])
                    
                    with col1:
                        st.write(product.get('part_number', '')[:20])
                    with col2:
                        st.write(product.get('model_name', '')[:15])
                    with col3:
                        st.write(product.get('sap_code', '')[:15])
                    with col4:
                        desc = product.get('description', '')
                        desc_preview = desc[:60] + "..." if len(desc) > 60 else desc
                        st.write(desc_preview)
                    with col5:
                        st.write(f"{product.get('price', 0)} USD")
                    with col6:
                        new_qty = st.number_input(
                            "Кол-во",
                            min_value=1,
                            max_value=999,
                            value=product.get('quantity', 1),
                            key=f"qty_{i}",
                            label_visibility="collapsed"
                        )
                        if new_qty != product.get('quantity', 1):
                            update_quantity(i, new_qty)
                            st.rerun()
                    with col7:
                        sum_val = product.get('price', 0) * product.get('quantity', 1)
                        st.write(f"{sum_val:.2f} USD")
                        total += sum_val
                    
                    with col7:
                        if st.button("X", key=f"remove_{i}", help="Удалить"):
                            remove_from_cart(i)
                            st.rerun()
                
                st.divider()
                
                col1, col2, col3, col4 = st.columns([2, 2, 2, 2])
                with col3:
                    st.write(f"**ИТОГО:** {total:.2f} USD")
                with col4:
                    if st.button("Очистить корзину", use_container_width=True):
                        clear_cart()
                        st.rerun()
        
        # Вкладка 4: Спецификация
        with tab4:
            st.subheader("Экспорт спецификации")
            
            if st.session_state.specification_cart:
                st.write(f"### Готово к экспорту: {len(st.session_state.specification_cart)} товаров")
                
                with st.expander("Предпросмотр спецификации"):
                    preview_data = []
                    for p in st.session_state.specification_cart:
                        preview_data.append({
                            "Part#": p.get('part_number', ''),
                            "Model Name": p.get('model_name', ''),
                            "SAP Code": p.get('sap_code', ''),
                            "Description": p.get('description', '')[:100] + "...",
                            "Цена": p.get('price', 0),
                            "Кол-во": p.get('quantity', 1),
                            "Сумма": p.get('price', 0) * p.get('quantity', 1)
                        })
                    st.dataframe(pd.DataFrame(preview_data), use_container_width=True)
                
                excel_data = generate_excel_specification(st.session_state.specification_cart)
                st.download_button(
                    label="Скачать спецификацию Excel",
                    data=excel_data,
                    file_name=f"specification_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="primary",
                    use_container_width=True
                )
            else:
                st.info("Корзина пуста. Добавьте товары через кнопку '+'")

if __name__ == "__main__":
    main()

