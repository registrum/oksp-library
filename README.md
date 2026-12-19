# Выдача книг в библиотеке

Вариант 1. Веб-интерфейс работает по адресу http://127.0.0.1:28091/.
Перед запуском задайте в окружении DB_PASSWORD (буквы и цифры), LIBRARY_PASSWORD. Учётная запись приложения — librarian. Не добавляйте значения в Git.

Запуск базы, сервиса, тестов и заполнение малой учебной базы:

    docker compose up -d --build --wait
    docker compose exec -T api pytest -q
    docker compose exec -T api python seed.py small

Команда `seed.py work` пересоздаёт только учебные записи этого проекта и создаёт 60 000 выдач. Замер `docker compose exec -T api python measure.py` выполняет прогрев, 20 повторов и отдельный визит для статистики PostgreSQL. 

| Метод и путь | Параметры | Ответ и ошибки |
|---|---|---|
| GET /api/loans | status, page, size | 200, items и total. 422 при неверных параметрах |
| GET /api/loans/{id} | ID выдачи | 200, карточка с читателем, книгой и штрафом. 404 при неизвестном ID |
| GET /api/summary | Нет | 200, число активных, просроченных и популярные книги |
| POST /api/loans | JSON с reader_id и copy_id | 201, выдача. 404 для неизвестной записи, 409 при просрочке или занятом экземпляре |
| POST /api/loans/{id}/return | ID выдачи | 200, выдача с датой возврата. 404 при неизвестном ID |
| GET /api/books/{id}/files/{kind} | ID книги, cover или scan | 200, PNG или PDF. 404 при отсутствии файла |
 
Маршруты требуют авторизации и возвращают 401 гостю. Правило стенда задаёт срок выдачи 14 дней и штраф 10 рублей за день просрочки. Повторный возврат сохраняет первоначальную дату.


## Нагрузка

На рабочей базе запустите ступень на 30 секунд. Для сводки задайте PROFILE=heavy. Удваивайте RATE до превышения порога.

    docker run --rm --network alexander_agafonov_default -v "$PWD:/load:ro" -e LIBRARY_PASSWORD grafana/k6:0.55.0 run -e PROFILE=mixed -e RATE=2 -e HEAVY=summary /load/step.js
