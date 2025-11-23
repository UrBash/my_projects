import os
from datetime import datetime

# 1. Получаем абсолютный путь к папке, где лежит calc.py
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# 2. Формируем полный путь к файлу history.txt в этой же папке
HISTORY_FILE = os.path.join(SCRIPT_DIR, "history.txt")


# Функции операций 
def add(x, y):
    return x + y

def subtract(x, y):
    return x - y

def multiply(x, y):
    return x * y

def divide(x, y):
    if y == 0:
        return 'Ошибка: делить на ноль нельзя!'
    return x / y

# Сохранение в историю
def save_to_history(operation_str, result):
    with open(HISTORY_FILE, "a", encoding="utf-8") as file:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        file.write(f"{timestamp} | {operation_str} = {result}\n")

# Основной код
print('Простой калькулятор')
print('Операции: +, -, *, /')

while True:
    operation = input("\nВыберите операцию (+, -, *, /) или 'выход' для завершения: ")

    if operation == 'выход':
        print('До свидания!')
        break

    if operation not in ['+', '-', '*', '/']:
        print('Неверная операция!')
        continue

    try:
        num1 = float(input('Введите первое число: '))
        num2 = float(input('Введите второе число: '))
    except ValueError:
        print('Введите числа!')
        continue

    # Формируем строку операции для истории
    operation_str = f"{num1} {operation} {num2}"

    # Выполняем вычисление
    if operation == '+':
        result = add(num1, num2)
    elif operation == '-':
        result = subtract(num1, num2)
    elif operation == '*':
        result = multiply(num1, num2)
    elif operation == '/':
        result = divide(num1, num2)

    print(f"Результат: {result}")

    # Сохраняем в историю (только если нет ошибки)
    if not isinstance(result, str) or "Ошибка" not in result:
        save_to_history(operation_str, result)