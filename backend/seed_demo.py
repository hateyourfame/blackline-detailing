"""Добавляет демонстрационную заявку в настроенную базу (при каждом запуске — новую)."""
from main import Lead, create_lead
result = create_lead(Lead(name='Тестовый клиент', phone='+7 999 123-45-67', car='BMW M4', service='Полировка', car_class='Седан', options=['Антидождь']))
print('Создана демонстрационная заявка №', result['id'])
