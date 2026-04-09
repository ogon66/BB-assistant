# analyze_excel.py
import pandas as pd

# Загружаем Excel БЕЗ предположения о заголовках
df = pd.read_excel("price_list.xlsx", header=None)

print("=" * 60)
print("АНАЛИЗ СТРУКТУРЫ EXCEL (БЕЗ ЗАГОЛОВКОВ)")
print("=" * 60)

print(f"\n📊 Размер: {df.shape[0]} строк × {df.shape[1]} колонок")

print(f"\n📝 ПЕРВЫЕ 5 СТРОК (ВСЕ КОЛОНКИ):")
for idx in range(min(5, len(df))):
    print(f"\n--- Строка {idx} ---")
    row = df.iloc[idx]
    for col in range(min(10, len(row))):  # Показываем первые 10 колонок
        val = row[col] if pd.notna(row[col]) else "NaN"
        print(f"   Колонка {col}: {val}")

print(f"\n🔍 ПОИСК СТРОКИ С ЗАГОЛОВКАМИ:")
for idx in range(min(10, len(df))):
    row = df.iloc[idx]
    row_str = " ".join([str(x) for x in row if pd.notna(x)]).lower()
    if 'part' in row_str or 'description' in row_str or 'list price' in row_str:
        print(f"\nСтрока {idx} ПОХОЖА НА ЗАГОЛОВКИ:")
        for col in range(len(row)):
            if pd.notna(row[col]):
                print(f"   Колонка {col}: {row[col]}")